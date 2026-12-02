"""6B: administratoriaus naudotojų valdymas – rolė, aktyvumas ir programuotojų specializacijos.

Visi veiksmai eina per `app.services.user_service` (tos pačios apsaugos kaip CLI): paskutinio
aktyvaus administratoriaus rolės pakeisti ar paskyros išjungti negalima, specializacijos tik
programuotojui ir tik iš `config.CATEGORY_LABELS`. Slaptažodžiai ir jų maišos nerodomi.
"""

from pathlib import Path
from urllib.parse import parse_qs, urlencode

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app import config
from app.auth import Session, check_csrf, require_admin
from app.db import get_connection, get_database_path, init_db
from app.routes.dashboard import SEARCH_MAX_LENGTH, base_context, templates
from app.services.user_service import (
    ASSIGNABLE_CATEGORIES,
    ROLE_LABELS,
    ROLES,
    ACTIVE_FILTERS,
    USER_SORTS,
    InvalidSpecialization,
    LastAdminError,
    categories_for_users,
    category_queues,
    change_active,
    change_role,
    get_user,
    query_users,
    set_developer_categories,
)
from app.services.pagination import page_url, parse_page

router = APIRouter()

_MESSAGES = {
    "role": "Rolė pakeista. Pakeitimas galioja iš karto." + " Jei naudotojas nebeatitinka pasirinktų filtrų, jis šiame sąraše neberodomas.",
    "active": "Paskyros aktyvumas pakeistas. Pakeitimas galioja iš karto." + " Jei naudotojas nebeatitinka pasirinktų filtrų, jis šiame sąraše neberodomas.",
    "categories": "Specializacijos išsaugotos. Klaidų matomumas atnaujintas iš karto.",
}
_LAST_ADMIN = "Negalima: tai paskutinis aktyvus administratorius. Pirmiausia suteikite administratoriaus rolę kitam naudotojui."
_SELF = "Savo paskyros rolės ar aktyvumo čia keisti negalima – tai turi atlikti kitas administratorius."


def _list_state(q: str = "", role: str = "", active: str = "", sort: str = "", page: str = "1") -> tuple[dict, bool]:
    """Sąrašo būsena (paieška, filtrai, rikiavimas, puslapis) – tik leidžiamos reikšmės."""
    invalid = bool((role and role not in ROLES) or (active and active not in ACTIVE_FILTERS)
                   or (sort and sort not in USER_SORTS))
    state = {
        "q": q.strip()[:SEARCH_MAX_LENGTH],
        "role": role if role in ROLES else "",
        "active": active if active in ACTIVE_FILTERS else "",
        "sort": sort if sort in USER_SORTS and sort != "newest" else "",
        "page": parse_page(page),
    }
    return state, invalid


def _state_from_return(return_query: str) -> dict:
    """POST formų paslėptas `return_query` -> ta pati validuota būsena (niekada ne savavališkas URL)."""
    raw = {key: values[0] for key, values in parse_qs(return_query[:1000]).items()}
    return _list_state(raw.get("q", ""), raw.get("role", ""), raw.get("active", ""), raw.get("sort", ""),
                       raw.get("page", "1"))[0]


def _render(request: Request, session: Session, conn, state: dict, message=None, error=None, status_code=200,
            invalid_filter=False) -> HTMLResponse:
    result = query_users(conn, state["q"], state["role"], state["active"], state["sort"] or "newest", state["page"])
    categories = categories_for_users(conn, [u.id for u in result.items])
    params = {k: v for k, v in state.items() if k != "page"}
    context = base_context(session, "users")
    context.update(
        # Šablonui perduodami tik rodomi laukai – ne slaptažodžio maiša.
        users=[{"id": u.id, "username": u.username, "email": u.email, "role": u.role,
                "is_active": u.is_active, "created_at": u.created_at,
                "categories": categories.get(u.id, [])} for u in result.items],
        page=result,
        pager={"prev": page_url("/admin/users", params, result.page - 1) if result.page > 1 else None,
               "next": page_url("/admin/users", params, result.page + 1) if result.page < result.pages else None},
        list_state=state, return_query=urlencode({**params, "page": result.page}),
        filters_active=any(params.values()), invalid_filter=invalid_filter,
        roles=ROLES, role_labels=ROLE_LABELS, assignable=ASSIGNABLE_CATEGORIES, queues=category_queues(conn),
        active_filters=ACTIVE_FILTERS, user_sorts={k: v[0] for k, v in USER_SORTS.items()},
        message=message, error=error,
    )
    return templates.TemplateResponse(request, "admin_users.html", context, status_code=status_code)


@router.get("/admin/users", response_class=HTMLResponse)
def users_page(
    request: Request,
    q: str = Query(""),
    role: str = Query(""),
    active: str = Query(""),
    sort: str = Query(""),
    page: str = Query("1"),
    message: str = Query(""),
    session: Session = Depends(require_admin),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse:
    state, invalid = _list_state(q, role, active, sort, page)
    with get_connection(database_path) as conn:
        init_db(conn)
        return _render(request, session, conn, state, message=_MESSAGES.get(message), invalid_filter=invalid)


def _done(kind: str, state: dict) -> RedirectResponse:
    """Po veiksmo grįžtama į tą patį sąrašo kontekstą (paieška, filtrai, rikiavimas, puslapis)."""
    params = {k: v for k, v in state.items() if k != "page"}
    url = page_url("/admin/users", params, state["page"])
    return RedirectResponse(url + ("&" if "?" in url else "?") + f"message={kind}", status_code=303)


@router.post("/admin/users/{user_id}/role", response_model=None)
def update_role(
    request: Request,
    user_id: int,
    role: str = Form(""),
    return_query: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_admin),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)
    state = _state_from_return(return_query)
    with get_connection(database_path) as conn:
        init_db(conn)
        if get_user(conn, user_id) is None:
            return _render(request, session, conn, state, error="Naudotojas nerastas.", status_code=404)
        if role not in ROLES:
            return _render(request, session, conn, state, error="Neleistina rolė.", status_code=400)
        if user_id == session.user_id:
            return _render(request, session, conn, state, error=_SELF, status_code=400)
        try:
            change_role(conn, user_id, role, actor_id=session.user_id)
        except LastAdminError:
            return _render(request, session, conn, state, error=_LAST_ADMIN, status_code=409)
    return _done("role", state)


@router.post("/admin/users/{user_id}/active", response_model=None)
def update_active(
    request: Request,
    user_id: int,
    active: str = Form(""),
    return_query: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_admin),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)
    state = _state_from_return(return_query)
    with get_connection(database_path) as conn:
        init_db(conn)
        if get_user(conn, user_id) is None:
            return _render(request, session, conn, state, error="Naudotojas nerastas.", status_code=404)
        if active not in ("0", "1"):
            return _render(request, session, conn, state, error="Neleistina aktyvumo reikšmė.", status_code=400)
        if user_id == session.user_id:
            return _render(request, session, conn, state, error=_SELF, status_code=400)
        try:
            change_active(conn, user_id, active == "1", actor_id=session.user_id)
        except LastAdminError:
            return _render(request, session, conn, state, error=_LAST_ADMIN, status_code=409)
    return _done("active", state)


@router.post("/admin/users/{user_id}/categories", response_model=None)
def update_categories(
    request: Request,
    user_id: int,
    categories: list[str] = Form([]),
    return_query: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(require_admin),
    database_path: Path = Depends(get_database_path),
) -> HTMLResponse | RedirectResponse:
    check_csrf(session, csrf_token)
    state = _state_from_return(return_query)
    with get_connection(database_path) as conn:
        init_db(conn)
        user = get_user(conn, user_id)
        if user is None:
            return _render(request, session, conn, state, error="Naudotojas nerastas.", status_code=404)
        if any(label not in ASSIGNABLE_CATEGORIES for label in categories):
            return _render(request, session, conn, state, error="Neleistina kategorija.", status_code=400)
        try:
            set_developer_categories(conn, user_id, categories, actor_id=session.user_id)
        except InvalidSpecialization:
            error = "Specializacijas galima priskirti tik naudotojui su programuotojo role."
            return _render(request, session, conn, state, error=error, status_code=400)
    return _done("categories", state)
