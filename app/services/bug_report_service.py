import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from app.db import add_casefold_function
from app.services.pagination import PAGE_SIZE, Page

STATUSES = ("new", "in_progress", "resolved")
TITLE_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 10000

_INSERT_SQL = """
INSERT INTO bug_reports (title, description, status, created_at, updated_at, reporter_user_id)
VALUES (?, ?, 'new', ?, ?, ?)
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_text(value: str) -> str:
    """Pašalina tarpus pradžioje / pabaigoje ir suvienodina eilučių pabaigas."""
    return value.replace("\r\n", "\n").strip()


def validate_report(title: str, description: str) -> dict[str, str]:
    """Grąžina klaidų pranešimus pagal lauką; tuščias žodynas reiškia teisingą formą."""
    errors: dict[str, str] = {}
    if not title:
        errors["title"] = "Įveskite klaidos pavadinimą."
    elif len(title) > TITLE_MAX_LENGTH:
        errors["title"] = (
            f"Pavadinimas per ilgas: leidžiama iki {TITLE_MAX_LENGTH} simbolių, "
            f"įvesta {len(title)}."
        )
    if not description:
        errors["description"] = "Įveskite išsamų klaidos aprašymą."
    elif len(description) > DESCRIPTION_MAX_LENGTH:
        errors["description"] = (
            f"Aprašymas per ilgas: leidžiama iki {DESCRIPTION_MAX_LENGTH} simbolių, "
            f"įvesta {len(description)}."
        )
    return errors


def create_bug_report(
    conn: sqlite3.Connection, title: str, description: str, reporter_user_id: int | None = None
) -> int:
    """Išsaugo naują pranešimą su būsena `new` ir grąžina jo ID.

    `reporter_user_id` – tik prisijungusio naudotojo pranešimui (6A); svečio pranešimas – NULL.
    """
    now = _utc_now()
    with conn:  # commit sėkmės atveju, kitaip rollback
        cursor = conn.execute(_INSERT_SQL, (title, description, now, now, reporter_user_id))
    return cursor.lastrowid


def list_reports_by_reporter(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """Tik nurodyto naudotojo pateikti pranešimai (6A „Mano pranešimai“), naujausi pirmi."""
    return conn.execute(
        "SELECT id, title, status, created_at, updated_at, resolved_at FROM bug_reports"
        " WHERE reporter_user_id = ? ORDER BY id DESC",
        (user_id,),
    ).fetchall()


REPORTER_SORTS = {"newest": "created_at DESC, id DESC", "oldest": "created_at ASC, id ASC"}


def query_reporter_reports(
    conn: sqlite3.Connection, user_id: int, search: str = "", status: str = "", sort: str = "newest", page: int = 1,
) -> "Page":
    """6E: testuotojo pranešimų puslapis – tik jo paties (`reporter_user_id`), paieška pagal ID ir pavadinimą."""
    add_casefold_function(conn)
    conditions, params = ["reporter_user_id = ?"], [user_id]
    if search:
        match = _ID_SEARCH.fullmatch(search.strip())
        if match:
            conditions.append("(id = ? OR instr(py_casefold(title), ?) > 0)")
            params += [int(match.group(1)), search.casefold()]
        else:
            conditions.append("instr(py_casefold(title), ?) > 0")
            params.append(search.casefold())
    if status in STATUSES:
        conditions.append("status = ?")
        params.append(status)
    where = " WHERE " + " AND ".join(conditions)
    total = conn.execute("SELECT COUNT(*) FROM bug_reports" + where, params).fetchone()[0]
    result = Page.build(total, page)
    items = conn.execute(
        "SELECT id, title, status, created_at, updated_at, resolved_at FROM bug_reports" + where
        + f" ORDER BY {REPORTER_SORTS.get(sort, REPORTER_SORTS['newest'])} LIMIT ? OFFSET ?",
        [*params, PAGE_SIZE, result.offset],
    ).fetchall()
    return result.with_items(items)


def reporter_statistics(conn: sqlite3.Connection, user_id: int) -> dict[str, int]:
    """6E: tik šio naudotojo pateiktų pranešimų skaičiai pagal būseną."""
    row = conn.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(status = 'new'), 0) AS new,"
        " COALESCE(SUM(status = 'in_progress'), 0) AS in_progress, COALESCE(SUM(status = 'resolved'), 0) AS resolved"
        " FROM bug_reports WHERE reporter_user_id = ?",
        (user_id,),
    ).fetchone()
    return dict(row)


def get_report_of_reporter(conn: sqlite3.Connection, report_id: int, user_id: int) -> sqlite3.Row | None:
    """Pranešimas tik jei jį pateikė šis naudotojas; svetimas ar neegzistuojantis – None."""
    return conn.execute(
        "SELECT id, title, description, status, created_at, updated_at, resolved_at FROM bug_reports"
        " WHERE id = ? AND reporter_user_id = ?",
        (report_id, user_id),
    ).fetchone()


# --- Vidinė klaidų valdymo aplinka (3 etapas) -------------------------------

# Filtro reikšmė įrašams, kurių žyma dar nenustatyta (NULL).
UNSET = "unset"
_LABEL_COLUMNS = ("category_label", "priority_label", "complexity_label")


@dataclass(frozen=True)
class ReportFilters:
    """Sąrašo filtrai; tuščia reikšmė reiškia „visi“."""

    search: str = ""
    status: str = ""
    category_label: str = ""
    priority_label: str = ""
    complexity_label: str = ""
    routing: str = ""  # 6B: queue | no_developer | review
    assignment: str = ""  # 6C: unassigned | mine (mine – tik su developer_id); 6E admin: assigned | unassigned
    classification: str = ""  # 6E: confirmed | unconfirmed


ASSIGNMENT_FILTERS = {"unassigned": "Nepriskirtos", "mine": "Mano prisiimtos"}


def _latest_prediction_sql(column: str, expression: str, only_ok: bool = True) -> str:
    """Naujausios prognozės (laukas fiksuotas, ne iš naudotojo) reikšmė `expression`."""
    status = " AND p.status = 'ok'" if only_ok else ""
    return (f"(SELECT {expression} FROM prediction_runs p WHERE p.bug_report_id = b.id "
            f"AND p.field = '{column}'{status} ORDER BY p.id DESC LIMIT 1)")


def _auto_label_sql(column: str) -> str:
    """Naujausia sėkminga automatinė prognozė."""
    return _latest_prediction_sql(column, "p.predicted_label")


# --- Paskirstymas pagal kategorijas (6B, pakeista 6C) ---------------------------------
#
# VIENINTELĖ paskirstymo taisyklė; ją naudoja administratoriaus ir programuotojo sąrašai,
# detalės, skaičiai ir visos POST operacijos (prisiėmimas, priskyrimas, būsena, kategorija).
# Kategorija, pagal kurią klaida patenka į programuotojų eilę (`routed_category`):
#   1) žmogaus nustatyta kategorija (bug_reports.category_label) visada turi pirmenybę;
#   2) kitaip – naujausias (aktualus) kategorijos prognozės paleidimas, jei jis sėkmingas (`ok`).
#      6C: `needs_review` (įvertis < 0,40 arba nepatikimas vertimas) paskirstymo NEBLOKUOJA –
#      tai tik įspėjimas `category_unreliable`;
#   3) `other`, nėra kategorijos arba naujausias prognozės paleidimas nepavyko -> NULL:
#      klaida lieka administratoriaus peržiūrai.
# Skaičiuojama kiekvienos užklausos metu, todėl pakeitimai galioja iš karto; nekopijuojama.
ROUTING_STATES = {
    "queue": "Programuotojų eilėje",
    "no_developer": "Nėra programuotojo",
    "review": "Reikia administratoriaus peržiūros",
}
# Efektyvi kategorija (6E: naudojama ir statistikoje): žmogaus kategorija, kitaip naujausio
# kategorijos prognozės paleidimo rezultatas, jei jis sėkmingas. `routed_category` = ta pati be `other`.
_EFFECTIVE_CATEGORY_SQL = (
    "CASE WHEN b.category_label IS NOT NULL THEN b.category_label ELSE "
    + _latest_prediction_sql(
        "category_label", "CASE WHEN p.status = 'ok' THEN p.predicted_label END", only_ok=False
    )
    + " END"
)
# Įspėjimas: kategoriją nustatė modelis (ne žmogus), o naujausia prognozė pažymėta peržiūrai.
_CATEGORY_UNRELIABLE_SQL = (
    "CASE WHEN b.category_label IS NULL THEN COALESCE("
    + _latest_prediction_sql("category_label", "CASE WHEN p.status = 'ok' THEN p.needs_review END", only_ok=False)
    + ", 0) ELSE 0 END"
)
# 6E: klasifikacija patvirtinta, kai visos trys žmogaus žymos nustatytos IR naujausias patvirtinimo
# įrašas sutampa su dabartinėmis reikšmėmis (po vėlesnio kategorijos koregavimo patvirtinimas
# nebelaikomas galiojančiu). Įrašams be patvirtinimų istorijos (seni / tiesiogiai įrašyti) pakanka
# trijų nustatytų žymų.
_CONFIRMED_SQL = (
    "CASE WHEN b.category_label IS NULL OR b.complexity_label IS NULL OR b.priority_label IS NULL THEN 0 "
    "WHEN NOT EXISTS (SELECT 1 FROM classification_confirmations c WHERE c.bug_report_id = b.id) THEN 1 "
    "ELSE COALESCE((SELECT c.category_label = b.category_label AND c.complexity_label = b.complexity_label "
    "AND c.priority_label = b.priority_label FROM classification_confirmations c "
    "WHERE c.bug_report_id = b.id ORDER BY c.id DESC LIMIT 1), 0) END"
)
# Eilę turi tik aktyvūs naudotojai su `developer` role (rolė / aktyvumas tikrinami kiekvieną kartą).
_ACTIVE_DEVELOPERS_SQL = (
    "SELECT COUNT(*) FROM developer_categories dc JOIN users u ON u.id = dc.user_id "
    "WHERE dc.category_label = r.routed_category AND u.role = 'developer' AND u.is_active = 1"
)
_ROUTING_STATE_SQL = (
    "CASE WHEN r.routed_category IS NULL THEN 'review' "
    f"WHEN ({_ACTIVE_DEVELOPERS_SQL}) > 0 THEN 'queue' ELSE 'no_developer' END"
)
# Prioriteto rangas rikiavimui ir „Reikia dėmesio“ blokui (P0 -> 0 ... P3 -> 3, nenustatytas -> NULL).
PRIORITY_ORDER = ("P0_critical", "P1_high", "P2_medium", "P3_low")
_PRIORITY_RANK_SQL = (
    "CASE COALESCE(r.priority_label, r.auto_priority_label) "
    + " ".join(f"WHEN '{label}' THEN {rank}" for rank, label in enumerate(PRIORITY_ORDER))
    + " END"
)


def routed_reports_sql() -> str:
    """CTE `s`: visi pranešimai su automatinėmis žymomis, jų patikimumu, efektyvia ir paskirstymo
    kategorija, paskirstymo būsena, patvirtinimo būsena, prioriteto rangu ir atsakingo vardu.
    VIENINTELĖ šių taisyklių apibrėžtis: ją naudoja sąrašai, skaičiai, statistika, detalės ir POST."""
    auto_columns = ", ".join(
        f"{_auto_label_sql(c)} AS auto_{c}, COALESCE({_latest_prediction_sql(c, 'p.needs_review')}, 0)"
        f" AS auto_{c}_review"
        for c in _LABEL_COLUMNS
    )
    return (
        f"WITH q AS (SELECT b.*, {auto_columns}, {_EFFECTIVE_CATEGORY_SQL} AS effective_category, "
        f"{_CATEGORY_UNRELIABLE_SQL} AS category_unreliable, {_CONFIRMED_SQL} AS classification_confirmed, "
        "(SELECT u.username FROM users u WHERE u.id = b.assigned_user_id) AS assignee_username "
        "FROM bug_reports b), "
        "r AS (SELECT q.*, NULLIF(q.effective_category, 'other') AS routed_category FROM q), "
        f"s AS (SELECT r.*, {_ROUTING_STATE_SQL} AS routing_state, ({_ACTIVE_DEVELOPERS_SQL}) AS developer_count, "
        f"{_PRIORITY_RANK_SQL} AS priority_rank FROM r) "
    )


_DEVELOPER_SCOPE_SQL = "routed_category IN (SELECT category_label FROM developer_categories WHERE user_id = ?)"

# --- 6E: sąrašų filtrai, rikiavimas ir puslapiavimas ------------------------------------

OPEN = "open"  # būsenos filtro reikšmė „neišspręstos“ (new + in_progress), ne nauja būsena
CLASSIFICATION_FILTERS = {"confirmed": "Patvirtinta", "unconfirmed": "Nepatvirtinta"}
ADMIN_ASSIGNMENT_FILTERS = {"assigned": "Priskirtos", "unassigned": "Nepriskirtos"}
SORTS = {  # leidžiamos rikiavimo išraiškos (naudotojo reikšmė niekada neįterpiama į SQL)
    "newest": ("Naujausios pirmiausia", "created_at DESC, id DESC"),
    "oldest": ("Seniausios pirmiausia", "created_at ASC, id ASC"),
    "priority_high": ("Aukščiausias prioritetas", "priority_rank IS NULL, priority_rank ASC, created_at DESC, id DESC"),
    "priority_low": ("Žemiausias prioritetas", "priority_rank IS NULL, priority_rank DESC, created_at DESC, id DESC"),
    "updated": ("Neseniai atnaujintos", "updated_at DESC, id DESC"),
}
SORT_LABELS = {key: label for key, (label, _) in SORTS.items()}
_ID_SEARCH = re.compile(r"#?\s*(\d{1,9})")


def _report_conditions(filters: ReportFilters, developer_id: int | None) -> tuple[list[str], list[object]]:
    """WHERE sąlygos, bendros sąrašui, bendram skaičiui ir statistikai (tos pačios prieigos taisyklės)."""
    conditions: list[str] = []
    params: list[object] = []
    if developer_id is not None:
        conditions.append(_DEVELOPER_SCOPE_SQL)
        params.append(developer_id)
    if filters.search:
        needle = filters.search.casefold()
        text = "(instr(py_casefold(title), ?) > 0 OR instr(py_casefold(description), ?) > 0)"
        match = _ID_SEARCH.fullmatch(filters.search.strip())
        if match:  # „#123“ arba „123“: konkretus ID arba tekste esantis skaičius
            conditions.append(f"(id = ? OR {text})")
            params += [int(match.group(1)), needle, needle]
        else:
            conditions.append(text)
            params += [needle, needle]
    if filters.status == OPEN:
        conditions.append("status != 'resolved'")
    elif filters.status:
        conditions.append("status = ?")
        params.append(filters.status)
    for column in _LABEL_COLUMNS:  # stulpelių pavadinimai fiksuoti, ne iš naudotojo
        value = getattr(filters, column)
        effective = f"COALESCE({column}, auto_{column})"
        if value == UNSET:
            conditions.append(f"{effective} IS NULL")
        elif value:
            conditions.append(f"{effective} = ?")
            params.append(value)
    if filters.routing:
        conditions.append("routing_state = ?")
        params.append(filters.routing)
    if filters.assignment == "unassigned":
        conditions.append("assigned_user_id IS NULL")
    elif filters.assignment == "assigned":
        conditions.append("assigned_user_id IS NOT NULL")
    elif filters.assignment == "mine" and developer_id is not None:
        conditions.append("assigned_user_id = ?")
        params.append(developer_id)
    if filters.classification == "confirmed":
        conditions.append("classification_confirmed = 1")
    elif filters.classification == "unconfirmed":
        conditions.append("classification_confirmed = 0")
    return conditions, params


def _where(conditions: list[str]) -> str:
    return (" WHERE " + " AND ".join(conditions)) if conditions else ""


def list_bug_reports(
    conn: sqlite3.Connection, filters: ReportFilters, developer_id: int | None = None
) -> list[sqlite3.Row]:
    """Visi tinkami pranešimai (naujausi viršuje) be puslapiavimo.

    Kategorijos / prioriteto / sudėtingumo filtras ir rodoma reikšmė: žmogaus žyma, o jei jos nėra –
    automatinė prognozė. Su `developer_id` – tik to programuotojo kategorijų eilėse esantys pranešimai.
    """
    add_casefold_function(conn)
    conditions, params = _report_conditions(filters, developer_id)
    sql = routed_reports_sql() + "SELECT * FROM s" + _where(conditions) + " ORDER BY created_at DESC, id DESC"
    return conn.execute(sql, params).fetchall()


def query_bug_reports(
    conn: sqlite3.Connection, filters: ReportFilters, page: int = 1, sort: str = "newest",
    developer_id: int | None = None,
) -> Page:
    """6E: vienas sąrašo puslapis (LIMIT / OFFSET DB lygiu) ir bendras skaičius su tomis pačiomis sąlygomis."""
    add_casefold_function(conn)
    conditions, params = _report_conditions(filters, developer_id)
    where = _where(conditions)
    total = conn.execute(routed_reports_sql() + "SELECT COUNT(*) FROM s" + where, params).fetchone()[0]
    result = Page.build(total, page)
    order = SORTS.get(sort, SORTS["newest"])[1]
    items = conn.execute(
        routed_reports_sql() + "SELECT * FROM s" + where + f" ORDER BY {order} LIMIT ? OFFSET ?",
        [*params, PAGE_SIZE, result.offset],
    ).fetchall()
    return result.with_items(items)


def routing_summary(conn: sqlite3.Connection) -> dict[str, int]:
    """Kiek pranešimų kiekvienoje paskirstymo būsenoje (administratoriaus indikatoriams)."""
    counts = dict.fromkeys(ROUTING_STATES, 0)
    for row in conn.execute(routed_reports_sql() + "SELECT routing_state, COUNT(*) AS n FROM s GROUP BY routing_state"):
        counts[row["routing_state"]] = row["n"]
    return counts


# --- 6E: statistika (agreguota SQL, ta pati CTE kaip sąrašuose) --------------------------


def admin_statistics(conn: sqlite3.Connection) -> dict[str, object]:
    """Administratoriaus rodikliai ir pasiskirstymai. NULL reikšmės rodomos kaip „nenustatyta“."""
    row = conn.execute(
        routed_reports_sql()
        + "SELECT COUNT(*) AS total, COALESCE(SUM(status = 'new'), 0) AS new,"
        " COALESCE(SUM(status = 'in_progress'), 0) AS in_progress, COALESCE(SUM(status = 'resolved'), 0) AS resolved,"
        " COALESCE(SUM(classification_confirmed = 0), 0) AS unconfirmed,"
        " COALESCE(SUM(routing_state = 'review'), 0) AS review FROM s"
    ).fetchone()

    def grouped(expression: str) -> dict[str | None, int]:
        sql = routed_reports_sql() + f"SELECT {expression} AS k, COUNT(*) AS n FROM s GROUP BY k"
        return {r["k"]: r["n"] for r in conn.execute(sql)}

    return {
        "totals": dict(row),
        "by_category": grouped("effective_category"),
        "by_priority": grouped("COALESCE(priority_label, auto_priority_label)"),
        "by_status": grouped("status"),
    }


def developer_statistics(conn: sqlite3.Connection, developer_id: int) -> dict[str, int]:
    """Programuotojo rodikliai – tik jo kategorijų eilėse esantys pranešimai (ta pati sąlyga kaip sąraše)."""
    row = conn.execute(
        routed_reports_sql()
        + "SELECT COUNT(*) AS total,"
        " COALESCE(SUM(assigned_user_id IS NULL AND status != 'resolved'), 0) AS free_open,"
        " COALESCE(SUM(assigned_user_id = ? AND status != 'resolved'), 0) AS mine_open,"
        " COALESCE(SUM(assigned_user_id = ? AND status = 'resolved'), 0) AS mine_resolved,"
        " COALESCE(SUM(assigned_user_id = ? AND classification_confirmed = 0), 0) AS mine_unconfirmed"
        f" FROM s WHERE {_DEVELOPER_SCOPE_SQL}",
        (developer_id, developer_id, developer_id, developer_id),
    ).fetchone()
    return dict(row)


def attention_reports(conn: sqlite3.Connection, developer_id: int, limit: int = 5) -> list[sqlite3.Row]:
    """„Reikia dėmesio“: neišspręstos savo kategorijų klaidos, priskirtos jam arba laisvos (ne kitų).

    Tvarka: 1) jam priskirtos P0/P1, 2) laisvos P0/P1, 3) kitos; tada prioritetas, seniausios, ID.
    """
    sql = (
        routed_reports_sql()
        + "SELECT *, CASE WHEN priority_rank <= 1 AND assigned_user_id = ? THEN 0"
        " WHEN priority_rank <= 1 AND assigned_user_id IS NULL THEN 1 ELSE 2 END AS attention_group"
        f" FROM s WHERE {_DEVELOPER_SCOPE_SQL} AND status != 'resolved'"
        " AND (assigned_user_id IS NULL OR assigned_user_id = ?)"
        " ORDER BY attention_group, priority_rank IS NULL, priority_rank, created_at ASC, id ASC LIMIT ?"
    )
    return conn.execute(sql, (developer_id, developer_id, developer_id, limit)).fetchall()


def developer_workload(conn: sqlite3.Connection, limit: int | None = None) -> tuple[list[sqlite3.Row], int]:
    """Aktyvių programuotojų dabartinis darbo krūvis pagal individualų priskyrimą (viena agreguota užklausa).

    `resolved_now` – šiuo metu jam priskirtos išspręstos klaidos, ne visų laikų produktyvumas.
    """
    total = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'developer' AND is_active = 1").fetchone()[0]
    sql = (
        "SELECT u.id, u.username,"
        " (SELECT group_concat(category_label, ',') FROM (SELECT category_label FROM developer_categories"
        "  WHERE user_id = u.id ORDER BY category_label)) AS categories,"
        " COALESCE(SUM(b.status != 'resolved'), 0) AS open_count,"
        " COALESCE(SUM(b.status = 'in_progress'), 0) AS in_progress,"
        " COALESCE(SUM(b.status = 'resolved'), 0) AS resolved_now"
        " FROM users u LEFT JOIN bug_reports b ON b.assigned_user_id = u.id"
        " WHERE u.role = 'developer' AND u.is_active = 1"
        " GROUP BY u.id ORDER BY open_count DESC, u.username COLLATE NOCASE ASC, u.id ASC"
    )
    params: tuple = ()
    if limit is not None:
        sql += " LIMIT ?"
        params = (limit,)
    return conn.execute(sql, params).fetchall(), total


def get_routed_report(
    conn: sqlite3.Connection, report_id: int, developer_id: int | None = None
) -> sqlite3.Row | None:
    """Pranešimas su paskirstymo informacija. Su `developer_id` – tik jei jis to programuotojo eilėje
    (kitaip None, todėl svetimos kategorijos klaida programuotojui atrodo kaip neegzistuojanti)."""
    sql = routed_reports_sql() + "SELECT * FROM s WHERE id = ?"
    params: list[object] = [report_id]
    if developer_id is not None:
        sql += f" AND {_DEVELOPER_SCOPE_SQL}"
        params.append(developer_id)
    return conn.execute(sql, params).fetchone()


def get_bug_report(conn: sqlite3.Connection, report_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM bug_reports WHERE id = ?", (report_id,)).fetchone()


def update_status(conn: sqlite3.Connection, report_id: int, new_status: str) -> bool:
    """Pakeičia būseną. Grąžina False, jei būsena jau tokia (nieko nekeičiama).

    `resolved_at` užpildomas perėjus į `resolved` ir išvalomas klaidą atidarius iš
    naujo, todėl jis visada atitinka dabartinę būseną. Įrašai niekada netrinami.
    """
    if new_status not in STATUSES:
        raise ValueError("neleistina būsena")
    now = _utc_now()
    with conn:
        current = conn.execute(
            "SELECT status FROM bug_reports WHERE id = ?", (report_id,)
        ).fetchone()
        if current is None:
            raise LookupError("pranešimas nerastas")
        if current["status"] == new_status:
            return False
        resolved_at = now if new_status == "resolved" else None
        conn.execute(
            "UPDATE bug_reports SET status = ?, updated_at = ?, resolved_at = ? WHERE id = ?",
            (new_status, now, resolved_at, report_id),
        )
    return True
