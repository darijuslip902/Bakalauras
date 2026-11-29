import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from app.db import add_casefold_function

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
    assignment: str = ""  # 6C: unassigned | mine (mine – tik su developer_id)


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
_ROUTED_CATEGORY_SQL = (
    "CASE WHEN b.category_label IS NOT NULL THEN NULLIF(b.category_label, 'other') ELSE "
    + _latest_prediction_sql(
        "category_label", "CASE WHEN p.status = 'ok' THEN NULLIF(p.predicted_label, 'other') END", only_ok=False
    )
    + " END"
)
# Įspėjimas: kategoriją nustatė modelis (ne žmogus), o naujausia prognozė pažymėta peržiūrai.
_CATEGORY_UNRELIABLE_SQL = (
    "CASE WHEN b.category_label IS NULL THEN COALESCE("
    + _latest_prediction_sql("category_label", "CASE WHEN p.status = 'ok' THEN p.needs_review END", only_ok=False)
    + ", 0) ELSE 0 END"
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


def routed_reports_sql() -> str:
    """CTE `s`: visi pranešimai su automatinėmis žymomis, jų patikimumu, paskirstymo kategorija,
    būsena ir atsakingo programuotojo vardu."""
    auto_columns = ", ".join(
        f"{_auto_label_sql(c)} AS auto_{c}, COALESCE({_latest_prediction_sql(c, 'p.needs_review')}, 0)"
        f" AS auto_{c}_review"
        for c in _LABEL_COLUMNS
    )
    return (
        f"WITH r AS (SELECT b.*, {auto_columns}, {_ROUTED_CATEGORY_SQL} AS routed_category, "
        f"{_CATEGORY_UNRELIABLE_SQL} AS category_unreliable, "
        "(SELECT u.username FROM users u WHERE u.id = b.assigned_user_id) AS assignee_username "
        "FROM bug_reports b), "
        f"s AS (SELECT r.*, {_ROUTING_STATE_SQL} AS routing_state, ({_ACTIVE_DEVELOPERS_SQL}) AS developer_count "
        "FROM r) "
    )




_DEVELOPER_SCOPE_SQL = "routed_category IN (SELECT category_label FROM developer_categories WHERE user_id = ?)"


def list_bug_reports(
    conn: sqlite3.Connection, filters: ReportFilters, developer_id: int | None = None
) -> list[sqlite3.Row]:
    """Grąžina pranešimus (naujausi viršuje), įskaitant išspręstus, pagal filtrus.

    Kategorijos / prioriteto / sudėtingumo filtras ir rodoma reikšmė: žmogaus patvirtinta žyma,
    o jei jos nėra – automatinė prognozė (`auto_<laukas>`, rodoma sąraše su žyma „auto“).
    6B: nurodžius `developer_id` grąžinami tik to programuotojo kategorijų eilėse esantys pranešimai
    (tikrinama SQL lygmeniu, todėl tai galioja ir filtrams, ir skaičiams).
    """
    add_casefold_function(conn)
    conditions: list[str] = []
    params: list[object] = []
    if developer_id is not None:
        conditions.append(_DEVELOPER_SCOPE_SQL)
        params.append(developer_id)
    if filters.search:
        conditions.append(
            "(instr(py_casefold(title), ?) > 0 OR instr(py_casefold(description), ?) > 0)"
        )
        needle = filters.search.casefold()
        params += [needle, needle]
    if filters.status:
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
    elif filters.assignment == "mine" and developer_id is not None:
        conditions.append("assigned_user_id = ?")
        params.append(developer_id)

    sql = routed_reports_sql() + "SELECT * FROM s"
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY created_at DESC, id DESC"
    return conn.execute(sql, params).fetchall()


def routing_summary(conn: sqlite3.Connection) -> dict[str, int]:
    """Kiek pranešimų kiekvienoje paskirstymo būsenoje (administratoriaus indikatoriams)."""
    counts = dict.fromkeys(ROUTING_STATES, 0)
    for row in conn.execute(routed_reports_sql() + "SELECT routing_state, COUNT(*) AS n FROM s GROUP BY routing_state"):
        counts[row["routing_state"]] = row["n"]
    return counts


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
