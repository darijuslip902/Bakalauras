"""6C: individualus prisiėmimas, priskyrimas, būsenos / kategorijos keitimas, komentarai ir istorija.

Visos rašymo operacijos vykdomos `BEGIN IMMEDIATE` transakcijoje: teisės ir dabartinė būsena
tikrinamos jau užrakinus DB rašymui, todėl dvi lygiagrečios užklausos negali, pvz., abi prisiimti
tos pačios klaidos. Pakeitimas ir jo istorijos įrašas (`bug_activity_log`) išsaugomi kartu;
nepavykus operacijai neįrašoma nieko. Paskirstymo taisyklė – tik `bug_report_service`
(`get_routed_report`, `routed_reports_sql`).
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app import config
from app.services import bug_report_service
from app.services.bug_report_service import STATUSES, get_routed_report, routed_reports_sql

COMMENT_MAX_LENGTH = 2000
REASON_MIN_LENGTH = 5
REASON_MAX_LENGTH = 500

ACTION_LABELS = {
    "claimed": "Prisiėmė klaidą",
    "unclaimed": "Atsisakė klaidos",
    "assigned": "Priskyrė atsakingą programuotoją",
    "reassigned": "Pakeitė atsakingą programuotoją",
    "unassigned": "Panaikino priskyrimą",
    "assignment_cleared": "Priskyrimas panaikintas automatiškai",
    "status_changed": "Pakeitė būseną",
    "category_changed": "Pakeitė kategoriją",
}


class WorkflowError(Exception):
    """Operacija atmesta. `status_code` – HTTP kodas, `message` – lietuviškas paaiškinimas."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ReportNotFound(WorkflowError):
    """Klaidos nėra arba ji naudotojui nepasiekiama (IDOR atveju – tas pats atsakymas)."""

    def __init__(self) -> None:
        super().__init__("Pranešimas nerastas.", 404)


def _utc_now() -> str:
    """Tas pats laiko šaltinis kaip pranešimų servise (vienas laikas visai operacijai)."""
    return bug_report_service._utc_now()


@contextmanager
def write_transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """Rašymo transakcija su iš karto paimtu rašymo užraktu (atominė patikra + pakeitimas)."""
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.rollback()
        raise
    conn.commit()


def log_activity(
    conn: sqlite3.Connection, report_id: int, actor_id: int | None, action: str,
    old_value: str | None = None, new_value: str | None = None, note: str | None = None,
    now: str | None = None,
) -> None:
    """Istorijos įrašas. Kviečiamas tik jau atidarytoje transakcijoje kartu su pakeitimu."""
    conn.execute(
        "INSERT INTO bug_activity_log (bug_report_id, actor_user_id, action, old_value, new_value, note,"
        " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (report_id, actor_id, action, old_value, new_value, note, now or _utc_now()),
    )


def _set_assignee(conn: sqlite3.Connection, report_id: int, user_id: int | None) -> None:
    conn.execute(
        "UPDATE bug_reports SET assigned_user_id = ?, updated_at = ? WHERE id = ?",
        (user_id, _utc_now(), report_id),
    )


def is_eligible_assignee(conn: sqlite3.Connection, user_id: int, category: str | None) -> bool:
    """Aktyvus `developer` su šios kategorijos specializacija."""
    if not category:
        return False
    row = conn.execute(
        "SELECT 1 FROM users u JOIN developer_categories dc ON dc.user_id = u.id"
        " WHERE u.id = ? AND u.role = 'developer' AND u.is_active = 1 AND dc.category_label = ?",
        (user_id, category),
    ).fetchone()
    return row is not None


def eligible_assignees(conn: sqlite3.Connection, category: str | None) -> list[sqlite3.Row]:
    """Kam administratorius gali priskirti klaidą (pagal jos paskirstymo kategoriją)."""
    if not category:
        return []
    return conn.execute(
        "SELECT u.id, u.username FROM users u JOIN developer_categories dc ON dc.user_id = u.id"
        " WHERE u.role = 'developer' AND u.is_active = 1 AND dc.category_label = ? ORDER BY u.username",
        (category,),
    ).fetchall()


def _username(conn: sqlite3.Connection, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    row = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    return row["username"] if row else f"#{user_id}"


def _scoped(conn: sqlite3.Connection, report_id: int, developer_id: int | None) -> sqlite3.Row:
    report = get_routed_report(conn, report_id, developer_id=developer_id)
    if report is None:
        raise ReportNotFound()
    return report


# --- Priskyrimų vientisumas -----------------------------------------------------------


def release_invalid_assignments(conn: sqlite3.Connection, actor_id: int | None, reason: str) -> int:
    """Panaikina priskyrimus naudotojams, kurie nebėra aktyvūs tos kategorijos programuotojai.

    Nevaldo transakcijos – kviečiama tos pačios transakcijos viduje, kurioje pakeista rolė,
    aktyvumas, specializacijos, kategorija ar prognozė. Grąžina panaikintų priskyrimų skaičių.
    """
    rows = conn.execute(
        routed_reports_sql()
        + "SELECT s.id, s.assigned_user_id FROM s WHERE s.assigned_user_id IS NOT NULL AND NOT EXISTS ("
        "SELECT 1 FROM users u JOIN developer_categories dc ON dc.user_id = u.id WHERE u.id = s.assigned_user_id"
        " AND u.role = 'developer' AND u.is_active = 1 AND dc.category_label = s.routed_category)"
    ).fetchall()
    for row in rows:
        old = _username(conn, row["assigned_user_id"])
        _set_assignee(conn, row["id"], None)
        log_activity(conn, row["id"], actor_id, "assignment_cleared", old, None, reason)
    return len(rows)


# --- Prisiėmimas ir priskyrimas -----------------------------------------------------------


def claim(conn: sqlite3.Connection, report_id: int, developer_id: int) -> bool:
    """Programuotojas prisiima nepriskirtą savo kategorijos klaidą. False – jau jo."""
    with write_transaction(conn):
        report = _scoped(conn, report_id, developer_id)
        if report["assigned_user_id"] == developer_id:
            return False
        if report["assigned_user_id"] is not None:
            raise WorkflowError(f"Klaidą jau prisiėmė {report['assignee_username']}. Perimti jos negalima.", 409)
        if not is_eligible_assignee(conn, developer_id, report["routed_category"]):
            raise ReportNotFound()
        updated = conn.execute(
            "UPDATE bug_reports SET assigned_user_id = ?, updated_at = ? WHERE id = ? AND assigned_user_id IS NULL",
            (developer_id, _utc_now(), report_id),
        )
        if updated.rowcount != 1:  # apsauga, jei DB būtų keičiama ne per šią funkciją
            raise WorkflowError("Klaidą ką tik prisiėmė kitas programuotojas.", 409)
        log_activity(conn, report_id, developer_id, "claimed", None, _username(conn, developer_id))
    return True


def unclaim(conn: sqlite3.Connection, report_id: int, developer_id: int) -> None:
    """Programuotojas atsisako savo prisiimtos klaidos (būsena nekeičiama)."""
    with write_transaction(conn):
        report = _scoped(conn, report_id, developer_id)
        if report["assigned_user_id"] != developer_id:
            raise WorkflowError("Atsisakyti galima tik savo prisiimtos klaidos.", 403)
        _set_assignee(conn, report_id, None)
        log_activity(conn, report_id, developer_id, "unclaimed", _username(conn, developer_id), None)


def admin_assign(conn: sqlite3.Connection, report_id: int, admin_id: int, assignee_id: int | None) -> bool:
    """Administratorius priskiria, pakeičia arba panaikina atsakingą. False – nieko nepakeista."""
    with write_transaction(conn):
        report = _scoped(conn, report_id, None)
        current = report["assigned_user_id"]
        if assignee_id == current:
            return False
        if assignee_id is None:
            _set_assignee(conn, report_id, None)
            log_activity(conn, report_id, admin_id, "unassigned", _username(conn, current), None)
            return True
        if not is_eligible_assignee(conn, assignee_id, report["routed_category"]):
            raise WorkflowError(
                "Priskirti galima tik aktyviam programuotojui, turinčiam šios klaidos kategorijos specializaciją.", 400
            )
        _set_assignee(conn, report_id, assignee_id)
        action = "assigned" if current is None else "reassigned"
        log_activity(conn, report_id, admin_id, action, _username(conn, current), _username(conn, assignee_id))
    return True


# --- Būsena ir kategorija -----------------------------------------------------------------


def change_status(
    conn: sqlite3.Connection, report_id: int, actor_id: int, new_status: str, developer: bool
) -> bool:
    """Keičia būseną. Programuotojas – tik savo prisiimtos klaidos. False – būsena ta pati."""
    if new_status not in STATUSES:
        raise WorkflowError("Neleistina būsena. Pasirinkite: Nauja, Taisoma arba Išspręsta.", 400)
    with write_transaction(conn):
        report = _scoped(conn, report_id, actor_id if developer else None)
        if developer and report["assigned_user_id"] != actor_id:
            if report["assigned_user_id"] is None:
                raise WorkflowError("Prieš keisdami būseną, pirmiausia prisiimkite klaidą.", 409)
            raise WorkflowError("Klaida priskirta kitam programuotojui – jos būsenos keisti negalite.", 403)
        if report["status"] == new_status:
            return False
        now = _utc_now()
        conn.execute(
            "UPDATE bug_reports SET status = ?, updated_at = ?, resolved_at = ? WHERE id = ?",
            (new_status, now, now if new_status == "resolved" else None, report_id),
        )
        log_activity(conn, report_id, actor_id, "status_changed", report["status"], new_status, now=now)
    return True


def validate_category_change(category: str, reason: str) -> str | None:
    if category not in config.CATEGORY_LABELS:
        return "Pasirinkite kategoriją iš sąrašo."
    if not REASON_MIN_LENGTH <= len(reason) <= REASON_MAX_LENGTH:
        return f"Trumpai paaiškinkite pakeitimo priežastį ({REASON_MIN_LENGTH}–{REASON_MAX_LENGTH} simbolių)."
    return None


def change_category(
    conn: sqlite3.Connection, report_id: int, developer_id: int, category: str, reason: str
) -> bool:
    """Programuotojas pakeičia kategoriją (tampa žmogaus nustatyta). False – kategorija ta pati.

    Prioritetas ir sudėtingumas nepatvirtinami, prognozės (`prediction_runs`) nekeičiamos.
    Faktiškai pakeitus kategoriją, individualus priskyrimas visada panaikinamas.
    """
    category, reason = category.strip(), reason.strip()
    error = validate_category_change(category, reason)
    if error:
        raise WorkflowError(error, 400)
    with write_transaction(conn):
        report = _scoped(conn, report_id, developer_id)
        assignee = report["assigned_user_id"]
        if assignee is not None and assignee != developer_id:
            raise WorkflowError("Klaida priskirta kitam programuotojui – jos kategorijos keisti negalite.", 403)
        current = report["category_label"] or report["auto_category_label"]
        if category == current:
            return False
        conn.execute(
            "UPDATE bug_reports SET category_label = ?, assigned_user_id = NULL, updated_at = ? WHERE id = ?",
            (category, _utc_now(), report_id),
        )
        log_activity(conn, report_id, developer_id, "category_changed", current, category, reason)
        if assignee is not None:
            log_activity(conn, report_id, developer_id, "assignment_cleared", _username(conn, assignee), None,
                         "Pakeista klaidos kategorija.")
    return True


# --- Komentarai ir istorija -------------------------------------------------------------


def add_comment(conn: sqlite3.Connection, report_id: int, user_id: int, body: str, developer: bool) -> None:
    body = body.replace("\r\n", "\n").strip()
    if not body:
        raise WorkflowError("Komentaras negali būti tuščias.", 400)
    if len(body) > COMMENT_MAX_LENGTH:
        raise WorkflowError(f"Komentaras per ilgas: leidžiama iki {COMMENT_MAX_LENGTH} simbolių.", 400)
    with write_transaction(conn):
        _scoped(conn, report_id, user_id if developer else None)
        conn.execute(
            "INSERT INTO bug_comments (bug_report_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
            (report_id, user_id, body, _utc_now()),
        )


def list_comments(conn: sqlite3.Connection, report_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT c.id, c.body, c.created_at, u.username FROM bug_comments c LEFT JOIN users u ON u.id = c.user_id"
        " WHERE c.bug_report_id = ? ORDER BY c.id",
        (report_id,),
    ).fetchall()


def activity_log(conn: sqlite3.Connection, report_id: int) -> list[sqlite3.Row]:
    """Chronologinė istorija (seniausi pirmi)."""
    return conn.execute(
        "SELECT a.*, u.username AS actor_username FROM bug_activity_log a"
        " LEFT JOIN users u ON u.id = a.actor_user_id WHERE a.bug_report_id = ? ORDER BY a.id",
        (report_id,),
    ).fetchall()
