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
from app.routes.dashboard import SEARCH_MAX_LENGTH, _allowed, base_context, templates
from app.services.bug_report_service import (
    ASSIGNMENT_FILTERS,
    STATUSES,
    UNSET,
    ReportFilters,
    get_routed_report,
    list_bug_reports,
)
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
}
_DASHBOARD_MESSAGES = {
    "category_changed": "Kategorija pakeista – klaida perkelta į naujos kategorijos eilę.",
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
    message: str = Query(""),
    session: Session = Depends(require_developer),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse:
    with get_connection(database_path) as conn:
        init_db(conn)
        categories = developer_categories(conn, session.user_id)
        own = {label: config.CATEGORY_LABELS[label] for label in categories}
        status, status_ok = _allowed(status, config.STATUS_LABELS, allow_unset=False)
        # Kategorijos filtras – tik savo kategorijos (eilėje esanti klaida visada turi kategoriją).
        category, category_ok = _allowed(category, own, allow_unset=False)
        priority, priority_ok = _allowed(priority, config.PRIORITY_LABELS)
        complexity, complexity_ok = _allowed(complexity, config.COMPLEXITY_LABELS)
        assignment, assignment_ok = _allowed(assignment, ASSIGNMENT_FILTERS, allow_unset=False)
        filters = ReportFilters(
            search=q.strip()[:SEARCH_MAX_LENGTH], status=status, category_label=category,
            priority_label=priority, complexity_label=complexity, assignment=assignment,
        )
        reports = list_bug_reports(conn, filters, developer_id=session.user_id) if categories else []

    context = _context(
        session, categories, reports=reports, filters=filters, unset=UNSET,
        filters_active=any(vars(filters).values()),
        invalid_filter=not (status_ok and category_ok and priority_ok and complexity_ok and assignment_ok),
        message=_DASHBOARD_MESSAGES.get(message),
    )
    return templates.TemplateResponse(request, "developer_dashboard.html", context)


def _render_detail(request, session, conn, report_id, message=None, error=None, status_code=200, form=None):
    """Detalės tik jei klaida šio programuotojo eilėje; kitaip 404 (tas pats kaip neegzistuojančiai)."""
    categories = developer_categories(conn, session.user_id)
    report = get_routed_report(conn, report_id, developer_id=session.user_id)
    if report is None:
        status_code, comments, history = 404, [], []
    else:
        comments, history = list_comments(conn, report_id), activity_log(conn, report_id)
    context = _context(
        session, categories, report=report, statuses=STATUSES, message=message, error=error,
        comments=comments, history=history, form=form or {},
        comment_max_length=COMMENT_MAX_LENGTH, reason_max_length=REASON_MAX_LENGTH,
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
