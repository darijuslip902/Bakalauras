"""Klasifikacijos patvirtinimas / pataisymas (5C; 6E – bendras administratoriui ir programuotojui).

Galiojančios žmogaus žymos saugomos `bug_reports` stulpeliuose; kiekvienas realus pakeitimas
papildomai įrašomas į `classification_confirmations` (kas, kada, ankstesnė reikšmė, tuo metu
buvusi ML prognozė). Automatinis klasifikavimas šių stulpelių niekada nekeičia.
"""

import sqlite3

from app import config
from app.services.bug_report_service import _utc_now, get_routed_report
from app.services.prediction_service import FIELDS, latest_predictions
from app.services.workflow_service import (
    ReportNotFound,
    WorkflowError,
    log_activity,
    release_invalid_assignments,
    validate_category_change,
    write_transaction,
)

ALLOWED = {
    "category_label": config.CATEGORY_LABELS,
    "complexity_label": config.COMPLEXITY_LABELS,
    "priority_label": config.PRIORITY_LABELS,
}
FIELD_TITLES = {
    "category_label": "Kategorija",
    "complexity_label": "Sudėtingumas",
    "priority_label": "Prioritetas",
}
SHORT = {"category_label": "category", "complexity_label": "complexity", "priority_label": "priority"}


def validate_classification(values: dict[str, str]) -> dict[str, str]:
    """Grąžina laukas -> klaidos pranešimas (tuščias žodynas, jei viskas gerai)."""
    errors = {}
    for field in FIELDS:
        value = (values.get(field) or "").strip()
        if not value:
            errors[field] = f"Pasirinkite lauką „{FIELD_TITLES[field]}“."
        elif value not in ALLOWED[field]:
            errors[field] = f"Neleistina reikšmė laukui „{FIELD_TITLES[field]}“."
    return errors


# confirm_classification_result rezultatai
UNCHANGED = "unchanged"
CONFIRMED = "confirmed"
CATEGORY_CHANGED = "category_changed"


def confirm_classification(
    conn: sqlite3.Connection, report_id: int, values: dict[str, str], username: str,
    actor_id: int | None = None, developer_id: int | None = None, reason: str = "",
) -> bool:
    """Bendras administratoriaus ir programuotojo klasifikacijos patvirtinimas (5C, 6E).

    Grąžina False, jei klasifikacija jau patvirtinta tomis pačiomis reikšmėmis (istorija nekuriama),
    kitaip True. Programuotojo atveju (`developer_id`) transakcijos viduje tikrinama, kad klaida jo
    kategorijų eilėje ir jo prisiimta; pakeitus kategoriją reikalinga priežastis, o individualus
    priskyrimas panaikinamas. Prognozės (`prediction_runs`) niekada nekeičiamos.
    Daugiau informacijos apie rezultatą – `confirm_classification_result`.
    """
    return UNCHANGED != (confirm_classification_result(
        conn, report_id, values, username, actor_id=actor_id, developer_id=developer_id, reason=reason,
    ))


def confirm_classification_result(
    conn: sqlite3.Connection, report_id: int, values: dict[str, str], username: str,
    actor_id: int | None = None, developer_id: int | None = None, reason: str = "",
) -> str:
    if validate_classification(values):
        raise ValueError("neleistinos klasifikacijos reikšmės")
    clean = {field: values[field].strip() for field in FIELDS}
    reason = (reason or "").strip()
    with write_transaction(conn):
        # Teisės, dabartinė kategorija ir priskyrimas – jau užrakinus DB rašymui.
        report = get_routed_report(conn, report_id, developer_id=developer_id)
        if report is None:
            if developer_id is not None:
                raise ReportNotFound()
            raise LookupError("pranešimas nerastas")
        if developer_id is not None and report["assigned_user_id"] != developer_id:
            if report["assigned_user_id"] is None:
                raise WorkflowError("Klasifikaciją galima patvirtinti tik prisiėmus klaidą.", 409)
            raise WorkflowError("Klaida priskirta kitam programuotojui – jos klasifikacijos keisti negalite.", 403)
        unchanged = all(report[field] == clean[field] for field in FIELDS)
        if unchanged and report["classification_confirmed"]:
            return UNCHANGED
        effective = report["category_label"] or report["auto_category_label"]
        category_changed = clean["category_label"] != effective
        if developer_id is not None and category_changed:
            error = validate_category_change(clean["category_label"], reason)
            if error:
                raise WorkflowError(error, 400)

        predicted = latest_predictions(conn, report_id)

        def predicted_value(field: str) -> str | None:
            item = predicted.get(field)
            return item["predicted_label"] if item is not None and item["status"] == "ok" else None

        now = _utc_now()
        conn.execute(
            "UPDATE bug_reports SET category_label = ?, complexity_label = ?, priority_label = ?,"
            " updated_at = ? WHERE id = ?",
            (clean["category_label"], clean["complexity_label"], clean["priority_label"], now, report_id),
        )
        conn.execute(
            "INSERT INTO classification_confirmations (bug_report_id, confirmed_by, confirmed_at,"
            " category_label, complexity_label, priority_label,"
            " previous_category, previous_complexity, previous_priority,"
            " predicted_category, predicted_complexity, predicted_priority)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (report_id, username, now, clean["category_label"], clean["complexity_label"],
             clean["priority_label"], report["category_label"], report["complexity_label"],
             report["priority_label"], predicted_value("category_label"),
             predicted_value("complexity_label"), predicted_value("priority_label")),
        )
        if category_changed:
            note = reason or "Administratorius patvirtino / pataisė klasifikaciją."
            log_activity(conn, report_id, actor_id, "category_changed", effective, clean["category_label"], note, now=now)
        if developer_id is not None and category_changed and report["assigned_user_id"] is not None:
            # Kaip 6C: programuotojui pakeitus kategoriją, individualus priskyrimas visada panaikinamas.
            conn.execute("UPDATE bug_reports SET assigned_user_id = NULL WHERE id = ?", (report_id,))
            log_activity(conn, report_id, actor_id, "assignment_cleared", username, None,
                         "Pakeista klaidos kategorija.", now=now)
        release_invalid_assignments(conn, actor_id, "Pakeista klaidos kategorija.")
    return CATEGORY_CHANGED if category_changed else CONFIRMED


def confirmation_history(conn: sqlite3.Connection, report_id: int) -> list[sqlite3.Row]:
    """Patvirtinimų istorija, naujausi pirmi."""
    return conn.execute(
        "SELECT * FROM classification_confirmations WHERE bug_report_id = ? ORDER BY id DESC",
        (report_id,),
    ).fetchall()


def is_confirmed(report: sqlite3.Row) -> bool:
    """Patvirtinta: jei eilutė turi `classification_confirmed` (6E CTE) – jis; kitaip visos trys žymos."""
    if "classification_confirmed" in report.keys():
        return bool(report["classification_confirmed"])
    return all(report[field] for field in FIELDS)


def form_values(report: sqlite3.Row, predictions: dict[str, sqlite3.Row]) -> dict[str, str]:
    """Formos pradinės reikšmės: patvirtinta žyma, kitaip naujausia ok ML prognozė, kitaip tuščia."""
    values = {}
    for field in FIELDS:
        prediction = predictions.get(field)
        auto = prediction["predicted_label"] if prediction is not None and prediction["status"] == "ok" else ""
        values[field] = report[field] or auto or ""
    return values
