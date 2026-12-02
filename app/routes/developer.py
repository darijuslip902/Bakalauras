"""Programuotojo darbo aplinka: tik jo specializacijų (kategorijų eilių) klaidos (6B) ir
individualus prisiėmimas, būsena, kategorijos keitimas, komentarai bei istorija (6C).

Prieiga tikrinama serveryje kiekvienoje užklausoje: rolė `developer` ir aktyvumas skaitomi iš DB
(`require_role`), o kategorijų priklausomybė ir priskyrimo taisyklės – `workflow_service`
transakcijoje. Svetimos kategorijos ar neegzistuojanti klaida grąžina tą patį 404 (IDOR).
"""

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app import config
from app.auth import Session, check_csrf, require_role
from app.db import get_connection, get_database_path, init_db
from app.routes.dashboard import STATUS_FILTERS, SEARCH_MAX_LENGTH, _allowed, base_context, pager, templates
from app.services.bug_report_service import (
    ASSIGNMENT_FILTERS,
    CLASSIFICATION_FILTERS,
    SORT_LABELS,
    STATUSES,
    UNSET,
    ReportFilters,
    attention_reports,
    developer_statistics,
    get_routed_report,
    query_bug_reports,
)
from app.services.classification_service import (
    CATEGORY_CHANGED,
    UNCHANGED,
    confirm_classification_result,
    confirmation_history,
    form_values,
    validate_classification,
)
from app.services.prediction_service import latest_predictions
from app.services.user_service import developer_categories
from app.services.workflow_service import (
    ACTION_LABELS,
    COMMENT_MAX_LENGTH,
    REASON_MAX_LENGTH,
    WorkflowError,
    activity_log,
    add_comment,
    change_category,
    change_status,
    claim,
    list_comments,
    unclaim,
)

router = APIRouter()
require_developer = require_role("developer")

_MESSAGES = {
    "status_updated": "Būsena sėkmingai pakeista.",
    "status_unchanged": "Būsena nepakeista: pasirinkta ta pati būsena.",
    "claimed": "Klaidą prisiėmėte. Dabar galite keisti jos būseną.",
    "claim_unchanged": "Ši klaida jau jūsų.",
    "unclaimed": "Klaidos atsisakėte – ji grąžinta į kategorijos eilę.",
    "comment_added": "Komentaras pridėtas.",
    "category_unchanged": "Kategorija nepakeista: pasirinkta ta pati kategorija.",
    "classification_confirmed": "Klasifikacija patvirtinta.",
    "classification_unchanged": "Klasifikacija jau patvirtinta tomis pačiomis reikšmėmis.",
}
_DASHBOARD_MESSAGES = {
    "category_changed": "Kategorija pakeista – klaida perkelta į naujos kategorijos eilę.",
    "classification_moved": "Klasifikacija patvirtinta, kategorija pakeista – klaida perkelta į naujos kategorijos eilę.",
}


def _context(session: Session, categories: list[str], **extra: object) -> dict[str, object]:
    context = base_context(session, "developer")
    context.update(
        my_categories=categories,
        my_category_labels={label: config.CATEGORY_LABELS[label] for label in categories},
        assignment_filters=ASSIGNMENT_FILTERS,
        action_labels=ACTION_LABELS,
        **extra,
    )
    return context


@router.get("/developer/dashboard", response_class=HTMLResponse)
def developer_dashboard(
    request: Request,
    q: str = Query(""),
    status: str = Query(""),
    category: str = Query(""),
    priority: str = Query(""),
    complexity: str = Query(""),
    assignment: str = Query(""),
    classification: str = Query(""),
    sort: str = Query(""),
    page: str = Query("1"),
    message: str = Query(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse:
    with get_connection(database_path) as conn:
        init_db(conn)
        categories = developer_categories(conn, session.user_id)
        own = {label: config.CATEGORY_LABELS[label] for label in categories}
        checks = []

        def allowed(value: str, labels: dict[str, str], allow_unset: bool = False) -> str:
            value, ok = _allowed(value, labels, allow_unset=allow_unset)
            checks.append(ok)
            return value

        filters = ReportFilters(
            search=q.strip()[:SEARCH_MAX_LENGTH], status=allowed(status, STATUS_FILTERS),
            # Kategorijos filtras – tik savo kategorijos (eilėje esanti klaida visada turi kategoriją).
            category_label=allowed(category, own),
            priority_label=allowed(priority, config.PRIORITY_LABELS, True),
            complexity_label=allowed(complexity, config.COMPLEXITY_LABELS, True),
            assignment=allowed(assignment, ASSIGNMENT_FILTERS),
            classification=allowed(classification, CLASSIFICATION_FILTERS),
        )
        sort = allowed(sort, SORT_LABELS) or "newest"
        params = {"q": filters.search, "status": filters.status, "category": filters.category_label,
                  "priority": filters.priority_label, "complexity": filters.complexity_label,
                  "assignment": filters.assignment, "classification": filters.classification,
                  "sort": "" if sort == "newest" else sort}
        # Visi skaičiai ir sąrašai – su ta pačia kategorijų sąlyga (developer_id) kaip sąrašas.
        result = query_bug_reports(conn, filters, page=page, sort=sort, developer_id=session.user_id)
        stats = developer_statistics(conn, session.user_id)
        attention = attention_reports(conn, session.user_id)

    context = _context(
        session, categories, reports=result.items, page=result, pager=pager("/developer/dashboard", params, result),
        params=params, sort=sort, filters=filters, unset=UNSET, stats=stats, attention=attention,
        filters_active=any(vars(filters).values()) or sort != "newest",
        invalid_filter=not all(checks),
        message=_DASHBOARD_MESSAGES.get(message),
    )
    return templates.TemplateResponse(request, "developer_dashboard.html", context)


def _render_detail(request, session, conn, report_id, message=None, error=None, status_code=200, form=None,
                   field_errors=None):
    """Detalės tik jei klaida šio programuotojo eilėje; kitaip 404 (tas pats kaip neegzistuojančiai)."""
    categories = developer_categories(conn, session.user_id)
    report = get_routed_report(conn, report_id, developer_id=session.user_id)
    predictions, confirmations, initial = {}, [], {}
    if report is None:
        status_code, comments, history = 404, [], []
    else:
        comments, history = list_comments(conn, report_id), activity_log(conn, report_id)
        predictions = latest_predictions(conn, report_id)
        confirmations = confirmation_history(conn, report_id)
        initial = form_values(report, predictions)
    context = _context(
        session, categories, report=report, statuses=STATUSES, message=message, error=error,
        comments=comments, history=history, form=form or {},
        comment_max_length=COMMENT_MAX_LENGTH, reason_max_length=REASON_MAX_LENGTH,
        predictions=predictions, confirmations=confirmations,
        last_confirmation=confirmations[0] if confirmations else None,
        classification_form={**initial, **{k: v for k, v in (form or {}).items() if k in initial}},
        field_errors=field_errors or {},
    )
    return templates.TemplateResponse(request, "developer_report_detail.html", context, status_code=status_code)


@router.get("/developer/reports/{report_id}", response_class=HTMLResponse)
def developer_report_detail(
    request: Request,
    report_id: int,
    message: str = Query(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse:
    with get_connection(database_path) as conn:
        init_db(conn)
        return _render_detail(request, session, conn, report_id, message=_MESSAGES.get(message))


def _run(request, session, database_path, report_id, action, form=None):
    """Vykdo veiksmą; klaidos atveju – detalių puslapis su lietuvišku paaiškinimu ir HTTP kodu."""
    with get_connection(database_path) as conn:
        init_db(conn)
        try:
            return action(conn)
        except WorkflowError as error:
            return _render_detail(request, session, conn, report_id, error=error.message,
                                  status_code=error.status_code, form=form)


def _detail(report_id: int, message: str) -> RedirectResponse:
    return RedirectResponse(f"/developer/reports/{report_id}?message={message}", status_code=303)


@router.post("/developer/reports/{report_id}/status", response_model=None)
def developer_change_status(
    request: Request,
    report_id: int,
    status: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)

    def action(conn):
        changed = change_status(conn, report_id, session.user_id, status, developer=True)
        return _detail(report_id, "status_updated" if changed else "status_unchanged")

    return _run(request, session, database_path, report_id, action)


@router.post("/developer/reports/{report_id}/claim", response_model=None)
def developer_claim(
    request: Request,
    report_id: int,
    csrf_token: str = Form(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    """Atsakingas visada yra pats prisijungęs naudotojas – formos laukai neturi įtakos."""
    check_csrf(session, csrf_token)

    def action(conn):
        return _detail(report_id, "claimed" if claim(conn, report_id, session.user_id) else "claim_unchanged")

    return _run(request, session, database_path, report_id, action)


@router.post("/developer/reports/{report_id}/unclaim", response_model=None)
def developer_unclaim(
    request: Request,
    report_id: int,
    csrf_token: str = Form(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)

    def action(conn):
        unclaim(conn, report_id, session.user_id)
        return _detail(report_id, "unclaimed")

    return _run(request, session, database_path, report_id, action)


@router.post("/developer/reports/{report_id}/category", response_model=None)
def developer_change_category(
    request: Request,
    report_id: int,
    category_label: str = Form(""),
    reason: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)

    def action(conn):
        if change_category(conn, report_id, session.user_id, category_label, reason):
            # Po perskirstymo klaida gali nebebūti šio programuotojo eilėje – grąžiname į sąrašą.
            return RedirectResponse("/developer/dashboard?message=category_changed", status_code=303)
        return _detail(report_id, "category_unchanged")

    form = {"category_label": category_label, "reason": reason}
    return _run(request, session, database_path, report_id, action, form=form)


@router.post("/developer/reports/{report_id}/comments", response_model=None)
def developer_add_comment(
    request: Request,
    report_id: int,
    body: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)

    def action(conn):
        add_comment(conn, report_id, session.user_id, body, developer=True)
        return _detail(report_id, "comment_added")

    return _run(request, session, database_path, report_id, action, form={"body": body})


@router.post("/developer/reports/{report_id}/classification", response_model=None)
def developer_confirm_classification(
    request: Request,
    report_id: int,
    category_label: str = Form(""),
    priority_label: str = Form(""),
    complexity_label: str = Form(""),
    reason: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    """6E: programuotojas patvirtina / koreguoja visą savo prisiimtos klaidos klasifikaciją.

    Teisės (kategorija, priskyrimas) tikrinamos serviso transakcijos viduje; formos laukai
    atsakingo ar kategorijų apribojimų nekeičia.
    """
    check_csrf(session, csrf_token)
    values = {"category_label": category_label.strip(), "complexity_label": complexity_label.strip(),
              "priority_label": priority_label.strip()}
    form = {**values, "reason": reason}

    def action(conn):
        errors = validate_classification(values)
        if errors:
            return _render_detail(request, session, conn, report_id, status_code=400, form=form, field_errors=errors,
                                  error="Klasifikacija neišsaugota: pataisykite pažymėtus laukus.")
        result = confirm_classification_result(conn, report_id, values, session.username, actor_id=session.user_id,
                                               developer_id=session.user_id, reason=reason)
        if result == CATEGORY_CHANGED:
            return RedirectResponse("/developer/dashboard?message=classification_moved", status_code=303)
        return _detail(report_id, "classification_unchanged" if result == UNCHANGED else "classification_confirmed")

    return _run(request, session, database_path, report_id, action, form=form)
