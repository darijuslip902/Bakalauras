"""6A: prisijungusio naudotojo „Mano pranešimai“. Rodomi tik jo paties pateikti pranešimai.

Nuosavybė tikrinama SQL užklausoje (`reporter_user_id = sesijos naudotojas`), todėl tiesioginis
svetimo pranešimo URL grąžina 404 – neatskleidžiama net tai, ar toks pranešimas egzistuoja.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app import config
from app.auth import Session, require_login
from app.db import get_connection, get_database_path, init_db
from app.services.bug_report_service import (
    REPORTER_SORTS,
    get_report_of_reporter,
    query_reporter_reports,
    reporter_statistics,
)
from app.services.pagination import page_url
from app.services.user_service import ROLE_LABELS

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "templates")


def _context(session: Session, **extra: object) -> dict[str, object]:
    return {
        "session": session,
        "active": "my_reports",
        "role_labels": ROLE_LABELS,
        "status_labels": config.STATUS_LABELS,
        **extra,
    }


@router.get("/my/reports", response_class=HTMLResponse)
def my_reports(
    request: Request,
    q: str = Query(""),
    status: str = Query(""),
    sort: str = Query(""),
    page: str = Query("1"),
    session: Session = Depends(require_login),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse:
    """6E: statistika, paieška (ID / pavadinimas), būsenos filtras, rikiavimas pagal datą ir puslapiavimas –
    visada tik šio naudotojo pranešimams."""
    search = q.strip()[:200]
    invalid = (status and status not in config.STATUS_LABELS) or (sort and sort not in REPORTER_SORTS)
    status = status if status in config.STATUS_LABELS else ""
    sort = sort if sort in REPORTER_SORTS else "newest"
    params = {"q": search, "status": status, "sort": "" if sort == "newest" else sort}
    with get_connection(database_path) as conn:
        init_db(conn)
        result = query_reporter_reports(conn, session.user_id, search, status, sort, page)
        stats = reporter_statistics(conn, session.user_id)
    pager = {
        "prev": page_url("/my/reports", params, result.page - 1) if result.page > 1 else None,
        "next": page_url("/my/reports", params, result.page + 1) if result.page < result.pages else None,
    }
    context = _context(
        session, reports=result.items, page=result, pager=pager, stats=stats, params=params,
        filters={"search": search, "status": status}, sort=sort, invalid_filter=bool(invalid),
        filters_active=bool(search or status or sort != "newest"),
    )
    return templates.TemplateResponse(request, "my_reports.html", context)


@router.get("/my/reports/{report_id}", response_class=HTMLResponse)
def my_report_detail(
    request: Request,
    report_id: int,
    session: Session = Depends(require_login),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse:
    with get_connection(database_path) as conn:
        init_db(conn)
        report = get_report_of_reporter(conn, report_id, session.user_id)
    status_code = 200 if report is not None else 404
    return templates.TemplateResponse(
        request, "my_report_detail.html", _context(session, report=report), status_code=status_code
    )
