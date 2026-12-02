"""6C: paskirstymo pakeitimas, individualus prisiėmimas, kategorijos keitimas, komentarai, istorija.

Laikina SQLite DB (tikra `data/bakalauras.sqlite3` neliečiama), be tinklo ir be tikrų modelių:
automatinės prognozės įrašomos tiesiai į `prediction_runs`.
"""

import sqlite3
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import connect, init_db
from app.services.bug_report_service import create_bug_report
from app.services.prediction_service import FieldPrediction, save_predictions
from app.services.user_service import change_active, change_role, set_developer_categories
from app.services.workflow_service import WorkflowError, claim
from tests.auth_utils import TEST_USERNAME, csrf_token
from tests.test_routing import RoutingSite, _ids


@pytest.fixture
def site(tmp_path: Path) -> RoutingSite:
    return RoutingSite(tmp_path)


def _token(client: TestClient, report_id: int) -> str:
    return csrf_token(client, f"/developer/reports/{report_id}")


def _post(client: TestClient, path: str, **data: str):
    return client.post(path, data=data, follow_redirects=False)


def _claim(client: TestClient, report_id: int):
    return _post(client, f"/developer/reports/{report_id}/claim", csrf_token=_token(client, report_id))


def _assignee(site: RoutingSite, report_id: int) -> int | None:
    return site.query("SELECT assigned_user_id FROM bug_reports WHERE id = ?", (report_id,))[0][0]


def _log(site: RoutingSite, report_id: int) -> list[tuple]:
    rows = site.query(
        "SELECT a.action, u.username, a.old_value, a.new_value, a.note FROM bug_activity_log a"
        " LEFT JOIN users u ON u.id = a.actor_user_id WHERE a.bug_report_id = ? ORDER BY a.id", (report_id,))
    return [tuple(row) for row in rows]


def _actions(site: RoutingSite, report_id: int) -> list[str]:
    return [row[0] for row in _log(site, report_id)]


# --- Paskirstymo logika (6C pakeitimas) ----------------------------------------------------


def test_low_score_category_is_routed_with_warning(site: RoutingSite) -> None:
    report_id = site.report("Mygtukas neveikia", predicted="ui", needs_review=True)
    developer = site.developer("jonas", ["ui"])
    admin = site.admin()

    routing = site.routing(report_id)
    assert (routing["routing_state"], routing["routed_category"], routing["category_unreliable"]) == ("queue", "ui", 1)
    page = developer.get("/developer/dashboard").text
    assert report_id in _ids(page) and "Nepatikima kategorija" in page
    assert "nepatikimai apdorojęs lietuvišką tekstą" in developer.get(f"/developer/reports/{report_id}").text
    admin_list = admin.get("/dashboard?routing=queue").text
    assert report_id in _ids(admin_list, "/dashboard/reports/") and "Nepatikima" in admin_list
    assert "Klaida vis tiek paskirstyta" in admin.get(f"/dashboard/reports/{report_id}").text
    assert "Programuotojų eilėje: 1" in admin.get("/dashboard").text


def test_unreliable_lithuanian_processing_does_not_block_routing(site: RoutingSite) -> None:
    report_id = site.report("Neveikia prisijungimas")
    conn = site.db()
    save_predictions(conn, report_id, [FieldPrediction(
        "category_label", "ok", "security", 0.91, True, "v", "Per maža vertimo aprėptis.", "lt", "glossary")])
    conn.close()
    developer = site.developer("jonas", ["security"])

    assert site.routing(report_id)["routing_state"] == "queue"
    assert report_id in _ids(developer.get("/developer/dashboard").text)


def test_failed_latest_prediction_goes_to_admin_even_after_older_success(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="ui")
    conn = site.db()
    save_predictions(conn, report_id, [FieldPrediction("category_label", "error", message="Modelis sugedo")])
    conn.close()
    developer = site.developer("jonas", ["ui"])

    assert site.routing(report_id)["routing_state"] == "review"
    assert report_id not in _ids(developer.get("/developer/dashboard").text)


def test_priority_and_complexity_reliability_kept_separately(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="ui")
    conn = site.db()
    save_predictions(conn, report_id, [
        FieldPrediction("priority_label", "ok", "P1_high", 0.3, True, "v"),
        FieldPrediction("complexity_label", "ok", "low", 0.9, False, "v"),
    ])
    conn.close()

    routing = site.routing(report_id)
    assert (routing["category_unreliable"], routing["auto_priority_label_review"],
            routing["auto_complexity_label_review"]) == (0, 1, 0)


def test_human_category_wins_over_newer_prediction(site: RoutingSite) -> None:
    report_id = site.report("Klaida", confirmed="database_data")
    conn = site.db()
    save_predictions(conn, report_id, [FieldPrediction("category_label", "ok", "ui", 0.99, False, "v2")])
    conn.close()

    routing = site.routing(report_id)
    assert (routing["routed_category"], routing["category_unreliable"]) == ("database_data", 0)


# --- Prisiėmimas ------------------------------------------------------------------------------


def test_developer_claims_unassigned_report_without_status_change(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])

    response = _claim(jonas, report_id)

    assert response.status_code == 303
    assert _assignee(site, report_id) == site.user_id("jonas")
    assert site.query("SELECT status FROM bug_reports")[0][0] == "new"
    assert _log(site, report_id) == [("claimed", "jonas", None, "jonas", None)]
    assert "Klaidą prisiėmėte" in jonas.get(response.headers["location"]).text
    # Kitas tos kategorijos programuotojas klaidą mato ir mato, kas atsakingas.
    assert report_id in _ids(petras.get("/developer/dashboard").text)
    other_view = petras.get(f"/developer/reports/{report_id}").text
    assert "jonas" in other_view and "Prisiimti klaidą" not in other_view
    assert "kitam programuotojui" in other_view


def test_two_developers_cannot_claim_same_report_concurrently(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    site.developer("jonas", ["ui"])
    site.developer("petras", ["ui"])
    ids = [site.user_id("jonas"), site.user_id("petras")]
    barrier = threading.Barrier(2)
    results: list[object] = []

    def attempt(user_id: int) -> None:
        conn = connect(site.db_path)
        try:
            barrier.wait()
            results.append(claim(conn, report_id, user_id))
        except WorkflowError as error:
            results.append(error.status_code)
        finally:
            conn.close()

    threads = [threading.Thread(target=attempt, args=(user_id,)) for user_id in ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results, key=str) == [409, True]
    assert _assignee(site, report_id) in ids
    assert _actions(site, report_id) == ["claimed"]


def test_developer_cannot_take_over_others_report(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])
    _claim(jonas, report_id)

    token = _token(petras, report_id)
    takeover = _post(petras, f"/developer/reports/{report_id}/claim", csrf_token=token,
                     assigned_user_id=str(site.user_id("petras")), user_id=str(site.user_id("petras")))
    release = _post(petras, f"/developer/reports/{report_id}/unclaim", csrf_token=token)

    assert takeover.status_code == 409 and "jau prisiėmė jonas" in takeover.text
    assert release.status_code == 403
    assert _assignee(site, report_id) == site.user_id("jonas")
    assert _actions(site, report_id) == ["claimed"]


def test_developer_cannot_change_status_or_category_of_others_report(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])
    _claim(jonas, report_id)
    token = _token(petras, report_id)

    status = _post(petras, f"/developer/reports/{report_id}/status", csrf_token=token, status="resolved")
    category = _post(petras, f"/developer/reports/{report_id}/category", csrf_token=token,
                     category_label="database_data", reason="Bandymas perimti")

    assert status.status_code == 403 and category.status_code == 403
    (row,) = site.query("SELECT status, category_label, assigned_user_id FROM bug_reports")
    assert tuple(row) == ("new", "ui", site.user_id("jonas"))
    assert _actions(site, report_id) == ["claimed"]


def test_developer_unclaims_own_report(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)
    token = _token(jonas, report_id)
    _post(jonas, f"/developer/reports/{report_id}/status", csrf_token=token, status="in_progress")

    response = _post(jonas, f"/developer/reports/{report_id}/unclaim", csrf_token=token)

    assert response.status_code == 303
    assert _assignee(site, report_id) is None
    assert site.query("SELECT status FROM bug_reports")[0][0] == "in_progress"
    assert _log(site, report_id)[-1] == ("unclaimed", "jonas", "jonas", None, None)
    assert report_id in _ids(jonas.get("/developer/dashboard?assignment=unassigned").text)


def test_developer_assignment_filters(site: RoutingSite) -> None:
    mine = site.report("Mano", confirmed="ui")
    others = site.report("Petro", confirmed="ui")
    free = site.report("Laisva", confirmed="ui")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])
    _claim(jonas, mine)
    _claim(petras, others)

    assert _ids(jonas.get("/developer/dashboard").text) == {mine, others, free}
    assert _ids(jonas.get("/developer/dashboard?assignment=unassigned").text) == {free}
    assert _ids(jonas.get("/developer/dashboard?assignment=mine").text) == {mine}
    invalid = jonas.get("/developer/dashboard?assignment=visi-kiti").text
    assert "Neteisinga filtro reikšmė" in invalid and _ids(invalid) == {mine, others, free}


# --- Administratoriaus priskyrimas -----------------------------------------------------------------


def test_admin_assigns_reassigns_and_unassigns(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    site.developer("jonas", ["ui"])
    site.developer("petras", ["ui"])
    admin = site.admin()
    token = csrf_token(admin, f"/dashboard/reports/{report_id}")
    path = f"/dashboard/reports/{report_id}/assignment"

    page = admin.get(f"/dashboard/reports/{report_id}").text
    assert '<option value="%d"' % site.user_id("jonas") in page
    assert _post(admin, path, csrf_token=token, assignee_id=str(site.user_id("jonas"))).status_code == 303
    assert _post(admin, path, csrf_token=token, assignee_id=str(site.user_id("petras"))).status_code == 303
    assert _post(admin, path, csrf_token=token, assignee_id=str(site.user_id("petras"))).headers["location"].endswith(
        "assignment_unchanged")
    assert _post(admin, path, csrf_token=token, assignee_id="").status_code == 303

    assert _assignee(site, report_id) is None
    assert _log(site, report_id) == [
        ("assigned", TEST_USERNAME, None, "jonas", None),
        ("reassigned", TEST_USERNAME, "jonas", "petras", None),
        ("unassigned", TEST_USERNAME, "petras", None, None),
    ]


def test_admin_can_assign_only_eligible_developer(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    unrouted = site.report("Kita", confirmed="other")
    site.developer("api", ["backend_api"])
    site.developer("isjungtas", ["ui"])
    site.change(change_active, site.user_id("isjungtas"), False)
    site.tester("tomas")
    admin = site.admin()
    token = csrf_token(admin, f"/dashboard/reports/{report_id}")

    for target in ("api", "isjungtas", "tomas", TEST_USERNAME):
        response = _post(admin, f"/dashboard/reports/{report_id}/assignment", csrf_token=token,
                         assignee_id=str(site.user_id(target)))
        assert response.status_code == 400 and "tik aktyviam programuotojui" in response.text
    assert _post(admin, f"/dashboard/reports/{report_id}/assignment", csrf_token=token,
                 assignee_id="abc").status_code == 400
    assert _post(admin, f"/dashboard/reports/{report_id}/assignment", csrf_token=token,
                 assignee_id="999").status_code == 400
    assert _post(admin, "/dashboard/reports/999/assignment", csrf_token=token, assignee_id="").status_code == 404
    site.developer("jonas", ["ui"])
    assert _post(admin, f"/dashboard/reports/{unrouted}/assignment", csrf_token=token,
                 assignee_id=str(site.user_id("jonas"))).status_code == 400
    assert site.query("SELECT COUNT(*) FROM bug_activity_log")[0][0] == 0
    assert site.query("SELECT COUNT(*) FROM bug_reports WHERE assigned_user_id IS NOT NULL")[0][0] == 0


def test_admin_status_change_is_logged(site: RoutingSite) -> None:
    report_id = site.report("Klaida")
    admin = site.admin()
    token = csrf_token(admin, f"/dashboard/reports/{report_id}")

    _post(admin, f"/dashboard/reports/{report_id}/status", csrf_token=token, status="resolved")
    _post(admin, f"/dashboard/reports/{report_id}/status", csrf_token=token, status="resolved")  # ta pati
    _post(admin, f"/dashboard/reports/{report_id}/status", csrf_token=token, status="bet-kas")

    assert _log(site, report_id) == [("status_changed", TEST_USERNAME, "new", "resolved", None)]
    history = admin.get(f"/dashboard/reports/{report_id}").text
    assert "Veiksmų istorija" in history and "Pakeitė būseną" in history and "Išspręsta" in history


# --- Programuotojo kategorijos keitimas ---------------------------------------------------------


def test_developer_changes_category_and_report_moves_to_new_queue(site: RoutingSite) -> None:
    report_id = site.report("Lėta užklausa", predicted="backend_api")
    api = site.developer("api", ["backend_api"])
    db = site.developer("dbdev", ["database_data"])
    _claim(api, report_id)
    token = _token(api, report_id)
    predictions_before = [tuple(r) for r in site.query("SELECT * FROM prediction_runs ORDER BY id")]

    response = _post(api, f"/developer/reports/{report_id}/category", csrf_token=token,
                     category_label="database_data", reason="Klaida susijusi su duomenų baze")

    assert response.status_code == 303
    assert response.headers["location"] == "/developer/dashboard?message=category_changed"
    assert "Kategorija pakeista" in api.get(response.headers["location"]).text
    (row,) = site.query("SELECT category_label, priority_label, complexity_label, status, assigned_user_id"
                        " FROM bug_reports")
    assert tuple(row) == ("database_data", None, None, "new", None)
    # Originali prognozė išsaugota, kiti laukai nepatvirtinti, klaidingų patvirtinimų nėra.
    assert [tuple(r) for r in site.query("SELECT * FROM prediction_runs ORDER BY id")] == predictions_before
    assert site.query("SELECT COUNT(*) FROM classification_confirmations")[0][0] == 0
    # Naujoje eilėje matoma, ankstesniam programuotojui – nebepasiekiama.
    assert report_id in _ids(db.get("/developer/dashboard").text)
    assert report_id not in _ids(api.get("/developer/dashboard").text)
    assert api.get(f"/developer/reports/{report_id}").status_code == 404
    assert _post(api, f"/developer/reports/{report_id}/status", csrf_token=token, status="resolved").status_code == 404
    assert _log(site, report_id) == [
        ("claimed", "api", None, "api", None),
        ("category_changed", "api", "backend_api", "database_data", "Klaida susijusi su duomenų baze"),
        ("assignment_cleared", "api", "api", None, "Pakeista klaidos kategorija."),
    ]
    detail = db.get(f"/developer/reports/{report_id}").text
    # 6D: šaltinis rodomas žyma „nustatyta žmogaus“ (be skliaustų).
    assert "Klaida susijusi su duomenų baze" in detail and ">nustatyta žmogaus</span>" in detail


def test_developer_keeps_access_when_holding_both_specializations(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="backend_api")
    both = site.developer("abu", ["backend_api", "database_data"])
    _claim(both, report_id)

    _post(both, f"/developer/reports/{report_id}/category", csrf_token=_token(both, report_id),
          category_label="database_data", reason="Iš tiesų duomenų bazė")

    assert both.get(f"/developer/reports/{report_id}").status_code == 200
    assert _assignee(site, report_id) is None  # priskyrimas vis tiek panaikintas


@pytest.mark.parametrize("category", ["other", "documentation"])
def test_category_change_to_other_or_without_developer_goes_to_admin(site: RoutingSite, category: str) -> None:
    report_id = site.report("Klaida", predicted="ui")
    ui = site.developer("uidev", ["ui"])

    _post(ui, f"/developer/reports/{report_id}/category", csrf_token=_token(ui, report_id),
          category_label=category, reason="Ne sąsajos klaida")

    expected = "review" if category == "other" else "no_developer"
    assert site.routing(report_id)["routing_state"] == expected
    assert report_id in _ids(site.admin().get(f"/dashboard?routing={expected}").text, "/dashboard/reports/")


def test_same_category_or_invalid_input_creates_no_history(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="ui")
    ui = site.developer("uidev", ["ui"])
    _claim(ui, report_id)
    token = _token(ui, report_id)
    path = f"/developer/reports/{report_id}/category"

    same = _post(ui, path, csrf_token=token, category_label="ui", reason="Tikrai sąsaja")
    no_reason = _post(ui, path, csrf_token=token, category_label="security", reason="  ")
    long_reason = _post(ui, path, csrf_token=token, category_label="security", reason="x" * 501)
    unknown = _post(ui, path, csrf_token=token, category_label="hacking", reason="Bandymas")

    assert same.status_code == 303 and same.headers["location"].endswith("category_unchanged")
    assert no_reason.status_code == long_reason.status_code == unknown.status_code == 400
    assert "priežastį" in no_reason.text
    (row,) = site.query("SELECT category_label, assigned_user_id FROM bug_reports")
    assert tuple(row) == (None, site.user_id("uidev"))
    assert _actions(site, report_id) == ["claimed"]


def test_developer_cannot_change_foreign_category_report_by_direct_post(site: RoutingSite) -> None:
    report_id = site.report("API klaida", confirmed="backend_api")
    ui = site.developer("uidev", ["ui"])
    token = csrf_token(ui, "/developer/dashboard")

    for path, data in ((f"/developer/reports/{report_id}/category", {"category_label": "ui", "reason": "Mano dabar"}),
                       (f"/developer/reports/{report_id}/claim", {}),
                       (f"/developer/reports/{report_id}/unclaim", {}),
                       (f"/developer/reports/{report_id}/comments", {"body": "Slaptas"}),
                       (f"/developer/reports/{report_id}/status", {"status": "resolved"})):
        assert _post(ui, path, csrf_token=token, **data).status_code == 404
    (row,) = site.query("SELECT category_label, status, assigned_user_id FROM bug_reports")
    assert tuple(row) == ("backend_api", "new", None)
    assert site.query("SELECT COUNT(*) FROM bug_comments")[0][0] == 0
    assert site.query("SELECT COUNT(*) FROM bug_activity_log")[0][0] == 0


# --- Komentarai ir istorija --------------------------------------------------------------------


def test_comments_and_history_survive_reassignment(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="backend_api")
    api = site.developer("api", ["backend_api"])
    db = site.developer("dbdev", ["database_data"])
    admin = site.admin()
    _claim(api, report_id)
    token = _token(api, report_id)
    _post(api, f"/developer/reports/{report_id}/comments", csrf_token=token, body="Atrodo kaip DB indeksas")
    _post(admin, f"/dashboard/reports/{report_id}/comments", csrf_token=csrf_token(admin, "/dashboard"),
          body="Patikrinkite migracijas")

    _post(api, f"/developer/reports/{report_id}/category", csrf_token=token,
          category_label="database_data", reason="Duomenų bazės problema")

    detail = db.get(f"/developer/reports/{report_id}").text
    for text in ("Atrodo kaip DB indeksas", "Patikrinkite migracijas", "Prisiėmė klaidą", "Pakeitė kategoriją",
                 "Priskyrimas panaikintas automatiškai"):
        assert text in detail
    assert detail.index("Atrodo kaip DB indeksas") < detail.index("Patikrinkite migracijas")
    assert site.query("SELECT COUNT(*) FROM bug_comments")[0][0] == 2
    admin_detail = admin.get(f"/dashboard/reports/{report_id}").text
    assert "Atrodo kaip DB indeksas" in admin_detail and "Duomenų bazės problema" in admin_detail


def test_comment_validation_and_html_escaping(site: RoutingSite) -> None:
    report_id = site.report("Klaida", confirmed="ui")
    ui = site.developer("uidev", ["ui"])
    token = _token(ui, report_id)
    path = f"/developer/reports/{report_id}/comments"

    empty = _post(ui, path, csrf_token=token, body="   \n ")
    too_long = _post(ui, path, csrf_token=token, body="a" * 2001)
    ok = _post(ui, path, csrf_token=token, body="<script>alert(1)</script>\nAntra eilutė")
    exact = _post(ui, path, csrf_token=token, body="b" * 2000)

    assert empty.status_code == too_long.status_code == 400
    assert "tuščias" in empty.text and "2000" in too_long.text
    assert ok.status_code == exact.status_code == 303
    page = ui.get(f"/developer/reports/{report_id}").text
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert site.query("SELECT COUNT(*) FROM bug_comments")[0][0] == 2


def test_tester_cannot_see_internal_comments_or_history(site: RoutingSite) -> None:
    tester = site.tester("tomas")
    site.submit(tester, "Mano klaida")
    (report_id,) = site.query("SELECT id FROM bug_reports")[0]
    site.change(lambda conn: conn.execute("UPDATE bug_reports SET category_label = 'ui'") and conn.commit())
    ui = site.developer("uidev", ["ui"])
    _claim(ui, report_id)
    _post(ui, f"/developer/reports/{report_id}/comments", csrf_token=_token(ui, report_id), body="Vidinė pastaba")

    own = tester.get(f"/my/reports/{report_id}")
    assert own.status_code == 200 and "Mano klaida" in own.text
    assert "Vidinė pastaba" not in own.text and "Veiksmų istorija" not in own.text and "Prisiėmė" not in own.text
    for path in (f"/developer/reports/{report_id}", f"/dashboard/reports/{report_id}"):
        assert tester.get(path, follow_redirects=False).status_code == 403
    token = csrf_token(tester, "/my/reports")
    for path in (f"/developer/reports/{report_id}/comments", f"/dashboard/reports/{report_id}/comments",
                 f"/developer/reports/{report_id}/claim", f"/dashboard/reports/{report_id}/assignment"):
        assert _post(tester, path, csrf_token=token, body="x", assignee_id="").status_code == 403
    guest = site.client()
    assert guest.get(f"/developer/reports/{report_id}", follow_redirects=False).status_code == 303
    assert site.query("SELECT COUNT(*) FROM bug_comments")[0][0] == 1


# --- Priskyrimų vientisumas --------------------------------------------------------------------


@pytest.mark.parametrize("change", ["deactivate", "role", "specialization"])
def test_user_changes_release_invalid_assignments(site: RoutingSite, change: str) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    other = site.report("Saugumas", confirmed="security")
    jonas = site.developer("jonas", ["ui", "security"])
    _claim(jonas, report_id)
    _claim(jonas, other)
    admin = site.admin()
    token = csrf_token(admin, "/admin/users")
    user_id = site.user_id("jonas")

    if change == "deactivate":
        _post(admin, f"/admin/users/{user_id}/active", csrf_token=token, active="0")
        released = {report_id, other}
    elif change == "role":
        _post(admin, f"/admin/users/{user_id}/role", csrf_token=token, role="tester")
        released = {report_id, other}
    else:
        _post(admin, f"/admin/users/{user_id}/categories", csrf_token=token, categories="security")
        released = {report_id}

    for rid in (report_id, other):
        expected = None if rid in released else user_id
        assert _assignee(site, rid) == expected
    for rid in released:
        assert _log(site, rid)[-1][:4] == ("assignment_cleared", TEST_USERNAME, "jonas", None)
        assert site.routing(rid)["routing_state"] in ("queue", "no_developer")
    assert len(_log(site, report_id)) >= 2  # ankstesnė istorija netrinama


def test_cli_and_service_changes_also_release_assignments(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)

    site.change(change_role, site.user_id("jonas"), "tester")

    assert _assignee(site, report_id) is None
    assert _log(site, report_id)[-1][:2] == ("assignment_cleared", None)  # CLI / sistema


def test_admin_category_change_releases_ineligible_assignment(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="ui")
    ui = site.developer("uidev", ["ui"])
    _claim(ui, report_id)
    admin = site.admin()
    token = csrf_token(admin, f"/dashboard/reports/{report_id}")

    _post(admin, f"/dashboard/reports/{report_id}/classification", csrf_token=token,
          category_label="ui", complexity_label="low", priority_label="P2_medium")
    assert _assignee(site, report_id) == site.user_id("uidev")  # kategorija ta pati – priskyrimas lieka
    _post(admin, f"/dashboard/reports/{report_id}/classification", csrf_token=token,
          category_label="security", complexity_label="low", priority_label="P2_medium")

    assert _assignee(site, report_id) is None
    assert [row[0] for row in _log(site, report_id)] == ["claimed", "category_changed", "assignment_cleared"]
    assert _log(site, report_id)[1][:4] == ("category_changed", TEST_USERNAME, "ui", "security")
    assert site.query("SELECT COUNT(*) FROM classification_confirmations")[0][0] == 2


def test_reclassification_changing_category_releases_assignment(site: RoutingSite) -> None:
    report_id = site.report("Klaida", predicted="ui")
    ui = site.developer("uidev", ["ui"])
    _claim(ui, report_id)
    conn = site.db()

    save_predictions(conn, report_id, [FieldPrediction("category_label", "ok", "ui", 0.5, False, "v2")])
    assert _assignee(site, report_id) == site.user_id("uidev")
    save_predictions(conn, report_id, [FieldPrediction("category_label", "ok", "security", 0.8, False, "v3")])
    conn.close()

    assert _assignee(site, report_id) is None
    assert _log(site, report_id)[-1][:2] == ("assignment_cleared", None)
    assert ui.get(f"/developer/reports/{report_id}").status_code == 404


# --- CSRF ir migracija --------------------------------------------------------------------------


@pytest.mark.parametrize("token", ["", "neteisingas"])
def test_new_post_routes_require_csrf(site: RoutingSite, token: str) -> None:
    report_id = site.report("Klaida", confirmed="ui")
    ui = site.developer("uidev", ["ui"])
    admin = site.admin()

    for client, path, data in (
        (ui, f"/developer/reports/{report_id}/claim", {}),
        (ui, f"/developer/reports/{report_id}/unclaim", {}),
        (ui, f"/developer/reports/{report_id}/category", {"category_label": "security", "reason": "Priežastis"}),
        (ui, f"/developer/reports/{report_id}/comments", {"body": "Komentaras"}),
        (admin, f"/dashboard/reports/{report_id}/assignment", {"assignee_id": str(site.user_id("uidev"))}),
        (admin, f"/dashboard/reports/{report_id}/comments", {"body": "Komentaras"}),
    ):
        assert _post(client, path, csrf_token=token, **data).status_code == 403
    (row,) = site.query("SELECT category_label, assigned_user_id FROM bug_reports")
    assert tuple(row) == ("ui", None)
    assert site.query("SELECT COUNT(*) FROM bug_comments")[0][0] == 0
    assert site.query("SELECT COUNT(*) FROM bug_activity_log")[0][0] == 0


def test_migration_adds_6c_schema_and_keeps_old_data(tmp_path: Path) -> None:
    path = tmp_path / "6b.sqlite3"
    conn = connect(path)
    init_db(conn)
    report_id = create_bug_report(conn, "Senas pranešimas", "Aprašymas")
    # DB, sukurta iki 6C: be naujų lentelių ir be assigned_user_id stulpelio.
    conn.executescript(
        "DROP TABLE bug_comments; DROP TABLE bug_activity_log; DROP INDEX idx_bug_reports_assigned;"
        "ALTER TABLE bug_reports DROP COLUMN assigned_user_id;"
    )
    assert "assigned_user_id" not in {row[1] for row in conn.execute("PRAGMA table_info(bug_reports)")}

    init_db(conn)
    init_db(conn)

    (row,) = conn.execute("SELECT title, status, assigned_user_id FROM bug_reports WHERE id = ?", (report_id,))
    assert tuple(row) == ("Senas pranešimas", "new", None)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"bug_comments", "bug_activity_log", "developer_categories"} <= tables
    foreign = {(r["table"], r["from"]) for r in conn.execute("PRAGMA foreign_key_list(bug_reports)")}
    assert ("users", "assigned_user_id") in foreign
    with pytest.raises(sqlite3.IntegrityError):  # tuščias komentaras neleidžiamas ir DB lygmeniu
        conn.execute("INSERT INTO bug_comments (bug_report_id, user_id, body, created_at) VALUES (?, 1, '', 't')",
                     (report_id,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO bug_activity_log (bug_report_id, action, created_at) VALUES (?, 'deleted', 't')",
                     (report_id,))
    conn.close()


def test_admin_routes_for_unknown_report_return_404(site: RoutingSite) -> None:
    admin = site.admin()
    token = csrf_token(admin, "/dashboard")
    assert _post(admin, "/dashboard/reports/999/comments", csrf_token=token, body="x").status_code == 404


def test_developer_without_spec_cannot_claim_via_service(site: RoutingSite) -> None:
    report_id = site.report("UI klaida", confirmed="ui")
    site.developer("jonas", ["ui"])
    site.change(set_developer_categories, site.user_id("jonas"), [])
    conn = site.db()
    with pytest.raises(WorkflowError) as error:
        claim(conn, report_id, site.user_id("jonas"))
    conn.close()
    assert error.value.status_code == 404
    assert _assignee(site, report_id) is None


def test_claim_is_rejected_when_report_was_taken_after_permission_check(
    site: RoutingSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deterministinė lenktynių imitacija: patikra mato pasenusią „nepriskirta“ būseną, bet sąlyginis
    UPDATE (`assigned_user_id IS NULL`) vis tiek neleidžia perrašyti jau prisiimtos klaidos."""
    from app.services import workflow_service

    report_id = site.report("UI klaida", confirmed="ui")
    site.developer("jonas", ["ui"])
    site.developer("petras", ["ui"])
    conn = site.db()
    stale = workflow_service.get_routed_report(conn, report_id)
    claim(conn, report_id, site.user_id("jonas"))
    monkeypatch.setattr(workflow_service, "get_routed_report", lambda *args, **kwargs: stale)

    with pytest.raises(WorkflowError) as error:
        claim(conn, report_id, site.user_id("petras"))
    conn.close()

    assert error.value.status_code == 409
    assert _assignee(site, report_id) == site.user_id("jonas")
    assert _actions(site, report_id) == ["claimed"]
