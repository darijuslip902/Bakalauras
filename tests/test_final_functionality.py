"""6E: programuotojo klasifikacijos patvirtinimas, statistika, paieška, filtrai, rikiavimas ir puslapiavimas.

Tik sintetiniai duomenys laikinoje SQLite DB (tikra naudotojo DB neliečiama), be tinklo ir be modelių.
"""

import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.services import classification_service
from app.services.bug_report_service import (
    ReportFilters,
    admin_statistics,
    attention_reports,
    developer_statistics,
    developer_workload,
    query_bug_reports,
    reporter_statistics,
)
from app.services.classification_service import (
    CATEGORY_CHANGED,
    UNCHANGED,
    confirm_classification,
    confirm_classification_result,
)
from app.services.pagination import Page, parse_page
from app.services.prediction_service import FieldPrediction, save_predictions
from app.services.user_service import change_active, query_users, set_role
from tests.auth_utils import TEST_USERNAME, csrf_token
from tests.test_routing import RoutingSite, _ids, _page_ids
from tests.test_workflow import _actions, _assignee, _claim, _log, _post, _token

GOOD = {"category_label": "ui", "priority_label": "P2_medium", "complexity_label": "low"}


@pytest.fixture
def site(tmp_path: Path) -> RoutingSite:
    return RoutingSite(tmp_path)


def _predict(site: RoutingSite, report_id: int, category=None, priority=None, complexity=None,
             review=False, status="ok") -> None:
    conn = site.db()
    items = []
    for field, value in (("category_label", category), ("priority_label", priority), ("complexity_label", complexity)):
        if value is not None or status != "ok":
            items.append(FieldPrediction(field, status, value if status == "ok" else None,
                                         0.3 if review else 0.9 if status == "ok" else None, review, "v"))
    save_predictions(conn, report_id, items)
    conn.close()


def _cat_report(site: RoutingSite, title: str, category: str) -> int:
    """Pranešimas tik su žmogaus nustatyta kategorija (prioritetas ir sudėtingumas nenustatyti)."""
    report_id = site.report(title)
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET category_label = ? WHERE id = ?",
                                           (category, report_id)), conn.commit()))
    return report_id


def _row(site: RoutingSite, report_id: int) -> sqlite3.Row:
    return site.routing(report_id)


def _classify(client: TestClient, report_id: int, reason: str = "", **values: str):
    data = {**GOOD, **values, "reason": reason, "csrf_token": _token(client, report_id)}
    return client.post(f"/developer/reports/{report_id}/classification", data=data, follow_redirects=False)


def _confirmations(site: RoutingSite, report_id: int) -> list[sqlite3.Row]:
    return site.query("SELECT * FROM classification_confirmations WHERE bug_report_id = ? ORDER BY id", (report_id,))


def _set_created(site: RoutingSite, report_id: int, created_at: str) -> None:
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET created_at = ?, updated_at = ? WHERE id = ?",
                                           (created_at, created_at, report_id)), conn.commit()))


# --- Programuotojo klasifikacijos patvirtinimas --------------------------------------------------


def test_developer_confirms_all_three_fields_of_claimed_report(site: RoutingSite) -> None:
    report_id = site.report("Mygtukas neveikia")
    _predict(site, report_id, "ui", "P2_medium", "low")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)
    page = jonas.get(f"/developer/reports/{report_id}").text
    assert "Patvirtinti klasifikaciją" in page and '<option value="P2_medium" selected>' in page

    response = _classify(jonas, report_id)

    assert response.status_code == 303 and response.headers["location"].endswith("classification_confirmed")
    row = _row(site, report_id)
    assert (row["category_label"], row["priority_label"], row["complexity_label"]) == ("ui", "P2_medium", "low")
    assert row["classification_confirmed"] == 1 and row["assigned_user_id"] == site.user_id("jonas")
    (confirmation,) = _confirmations(site, report_id)
    assert confirmation["confirmed_by"] == "jonas" and confirmation["previous_category"] is None
    assert confirmation["predicted_priority"] == "P2_medium"
    detail = jonas.get(response.headers["location"]).text
    assert "Klasifikacija patvirtinta." in detail and "Patvirtino: <strong>jonas</strong>" in detail
    assert _actions(site, report_id) == ["claimed"]  # kategorija nepasikeitė – istorijoje nėra pakeitimo


def test_priority_and_complexity_change_keeps_assignment(site: RoutingSite) -> None:
    report_id = site.report("Klaida")
    _predict(site, report_id, "ui", "P2_medium", "low")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)

    _classify(jonas, report_id, priority_label="P0_critical", complexity_label="high")

    row = _row(site, report_id)
    assert (row["priority_label"], row["complexity_label"], row["assigned_user_id"]) == (
        "P0_critical", "high", site.user_id("jonas"))
    assert _confirmations(site, report_id)[-1]["predicted_complexity"] == "low"


def test_unreliable_but_correct_category_can_be_confirmed(site: RoutingSite) -> None:
    report_id = site.report("Klaida")
    _predict(site, report_id, "ui", "P1_high", "medium", review=True)
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)
    assert _row(site, report_id)["category_unreliable"] == 1

    response = _classify(jonas, report_id, priority_label="P1_high", complexity_label="medium")

    assert response.status_code == 303
    row = _row(site, report_id)
    assert row["category_unreliable"] == 0 and row["assigned_user_id"] == site.user_id("jonas")
    assert "Nepatikima kategorija" not in jonas.get(f"/developer/reports/{report_id}").text


def test_category_change_requires_reason_and_reroutes(site: RoutingSite) -> None:
    report_id = site.report("Lėta užklausa")
    _predict(site, report_id, "backend_api", "P2_medium", "low")
    api = site.developer("api", ["backend_api"])
    dbdev = site.developer("dbdev", ["database_data"])
    _claim(api, report_id)
    predictions_before = [tuple(r) for r in site.query("SELECT * FROM prediction_runs ORDER BY id")]

    no_reason = _classify(api, report_id, category_label="database_data", priority_label="P1_high")
    assert no_reason.status_code == 400 and "priežastį" in no_reason.text
    assert _row(site, report_id)["category_label"] is None and _confirmations(site, report_id) == []
    assert _actions(site, report_id) == ["claimed"]

    moved = _classify(api, report_id, reason="Klaida duomenų bazėje", category_label="database_data",
                      priority_label="P1_high")

    assert moved.status_code == 303 and moved.headers["location"] == "/developer/dashboard?message=classification_moved"
    assert "Klasifikacija patvirtinta, kategorija pakeista" in api.get(moved.headers["location"]).text
    row = _row(site, report_id)
    assert (row["category_label"], row["priority_label"], row["assigned_user_id"]) == ("database_data", "P1_high", None)
    assert row["routing_state"] == "queue" and row["classification_confirmed"] == 1
    assert api.get(f"/developer/reports/{report_id}").status_code == 404
    assert report_id in _ids(dbdev.get("/developer/dashboard").text)
    assert _log(site, report_id)[1:] == [
        ("category_changed", "api", "backend_api", "database_data", "Klaida duomenų bazėje"),
        ("assignment_cleared", "api", "api", None, "Pakeista klaidos kategorija."),
    ]
    assert [tuple(r) for r in site.query("SELECT * FROM prediction_runs ORDER BY id")] == predictions_before


@pytest.mark.parametrize(("category", "state"), [("other", "review"), ("documentation", "no_developer")])
def test_category_change_without_developers_goes_to_admin(site: RoutingSite, category: str, state: str) -> None:
    report_id = _cat_report(site, "Klaida", "ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)

    _classify(jonas, report_id, reason="Ne sąsajos klaida", category_label=category)

    assert _row(site, report_id)["routing_state"] == state
    assert report_id in _ids(site.admin().get(f"/dashboard?routing={state}").text, "/dashboard/reports/")


def test_classification_requires_own_claim(site: RoutingSite) -> None:
    free = _cat_report(site, "Laisva", "ui")
    taken = _cat_report(site, "Užimta", "ui")
    foreign = _cat_report(site, "Svetima", "security")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])
    _claim(petras, taken)

    assert _classify(jonas, free).status_code == 409
    assert _classify(jonas, taken).status_code == 403
    token = csrf_token(jonas, "/developer/dashboard")
    forged = jonas.post(f"/developer/reports/{foreign}/classification",
                        data={**GOOD, "csrf_token": token, "assigned_user_id": str(site.user_id("jonas"))})
    assert forged.status_code == 404
    assert site.query("SELECT COUNT(*) FROM classification_confirmations")[0][0] == 0
    assert [tuple(r) for r in site.query("SELECT priority_label, assigned_user_id FROM bug_reports ORDER BY id")] == [
        (None, None), (None, site.user_id("petras")), (None, None)]
    assert "Patvirtinti klasifikaciją</h3>" not in jonas.get(f"/developer/reports/{free}").text


def test_tester_guest_and_csrf_cannot_confirm(site: RoutingSite) -> None:
    report_id = _cat_report(site, "Klaida", "ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)
    tester = site.tester("tomas")

    assert tester.post(f"/developer/reports/{report_id}/classification",
                       data={**GOOD, "csrf_token": csrf_token(tester, "/my/reports")}).status_code == 403
    assert site.client().post(f"/developer/reports/{report_id}/classification", data=GOOD,
                              follow_redirects=False).headers["location"].startswith("/login")
    assert jonas.post(f"/developer/reports/{report_id}/classification",
                      data={**GOOD, "csrf_token": "netinkamas"}).status_code == 403
    assert site.query("SELECT COUNT(*) FROM classification_confirmations")[0][0] == 0


@pytest.mark.parametrize("bad", [{"priority_label": "P9"}, {"complexity_label": ""}, {"category_label": "<script>"}])
def test_invalid_classification_values_rejected(site: RoutingSite, bad: dict) -> None:
    report_id = _cat_report(site, "Klaida", "ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)

    response = _classify(jonas, report_id, reason="Priežastis", **bad)

    assert response.status_code == 400 and "<script>" not in response.text
    assert _confirmations(site, report_id) == []
    assert _row(site, report_id)["priority_label"] is None


def test_failed_operation_rolls_back_everything(site: RoutingSite, monkeypatch: pytest.MonkeyPatch) -> None:
    report_id = _cat_report(site, "Klaida", "ui")
    site.developer("jonas", ["ui"])
    site.developer("dbdev", ["database_data"])
    conn = site.db()
    from app.services.workflow_service import claim

    claim(conn, report_id, site.user_id("jonas"))

    def boom(*args, **kwargs):
        raise RuntimeError("imituota klaida")

    monkeypatch.setattr(classification_service, "release_invalid_assignments", boom)
    with pytest.raises(RuntimeError):
        confirm_classification_result(conn, report_id, {**GOOD, "category_label": "database_data"}, "jonas",
                                      actor_id=site.user_id("jonas"), developer_id=site.user_id("jonas"),
                                      reason="Duomenų bazė")
    conn.close()

    row = _row(site, report_id)
    assert (row["category_label"], row["priority_label"], row["assigned_user_id"]) == ("ui", None, site.user_id("jonas"))
    assert _confirmations(site, report_id) == [] and _actions(site, report_id) == ["claimed"]


def test_repeated_identical_confirmation_creates_no_duplicate(site: RoutingSite) -> None:
    report_id = _cat_report(site, "Klaida", "ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)

    first = _classify(jonas, report_id)
    second = _classify(jonas, report_id)

    assert first.headers["location"].endswith("classification_confirmed")
    assert second.headers["location"].endswith("classification_unchanged")
    assert len(_confirmations(site, report_id)) == 1


def test_confirmation_becomes_stale_after_later_category_correction(site: RoutingSite) -> None:
    report_id = site.report("Klaida")
    _predict(site, report_id, "ui", "P2_medium", "low")
    admin = site.admin()
    token = csrf_token(admin, f"/dashboard/reports/{report_id}")
    admin.post(f"/dashboard/reports/{report_id}/classification", data={**GOOD, "csrf_token": token})
    assert _row(site, report_id)["classification_confirmed"] == 1
    jonas = site.developer("jonas", ["ui"])

    # 6C kelias (neprisiimta klaida): tik kategorija su priežastimi.
    _post(jonas, f"/developer/reports/{report_id}/category", csrf_token=_token(jonas, report_id),
          category_label="security", reason="Tai saugumo klaida")

    row = _row(site, report_id)
    assert (row["category_label"], row["priority_label"], row["classification_confirmed"]) == ("security", "P2_medium", 0)
    assert report_id in _ids(admin.get("/dashboard?classification=unconfirmed").text, "/dashboard/reports/")
    assert "Laukia patvirtinimo" in admin.get(f"/dashboard/reports/{report_id}").text
    # Pakartotinis patvirtinimas tomis pačiomis reikšmėmis vėl galioja ir sukuria naują įrašą.
    confirm_classification(site.db(), report_id, {**GOOD, "category_label": "security"}, "admin")
    assert _row(site, report_id)["classification_confirmed"] == 1 and len(_confirmations(site, report_id)) == 2


def test_reclassification_does_not_overwrite_human_values(site: RoutingSite) -> None:
    report_id = site.report("Klaida")
    jonas = site.developer("jonas", ["ui"])
    _predict(site, report_id, "ui", "P2_medium", "low")
    _claim(jonas, report_id)
    _classify(jonas, report_id, priority_label="P0_critical")

    _predict(site, report_id, "ui", "P3_low", "high")

    row = _row(site, report_id)
    assert (row["priority_label"], row["complexity_label"], row["classification_confirmed"]) == ("P0_critical", "low", 1)


def test_form_has_no_arbitrary_default_without_prediction(site: RoutingSite) -> None:
    report_id = _cat_report(site, "Klaida", "ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, report_id)

    page = jonas.get(f"/developer/reports/{report_id}").text
    form = page.split('action="/developer/reports/%d/classification"' % report_id, 1)[1].split("</form>", 1)[0]

    assert '<option value="ui" selected>' in form  # žmogaus kategorija
    assert len(re.findall(r'<option value="" selected disabled>', form)) == 2  # prioritetas ir sudėtingumas
    assert "P2_medium\" selected" not in form


# --- Statistika ------------------------------------------------------------------------------------


def test_admin_statistics_match_database(site: RoutingSite) -> None:
    a = _cat_report(site, "A", "ui")
    b = site.report("B")
    _predict(site, b, "security", "P0_critical", "low")
    c = site.report("C")
    _predict(site, c, status="error")
    d = site.report("D")  # be prognozės
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET priority_label = 'P3_low', status = 'resolved'"
                                           " WHERE id = ?", (b,)), conn.commit()))
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET status = 'in_progress' WHERE id = ?", (a,)),
                              conn.commit()))

    stats = admin_statistics(site.db())

    assert stats["totals"] == {"total": 4, "new": 2, "in_progress": 1, "resolved": 1, "unconfirmed": 4, "review": 2}
    assert stats["by_category"] == {"ui": 1, "security": 1, None: 2}
    assert stats["by_priority"] == {"P3_low": 1, None: 3}  # žmogaus P3 pirmenybė prieš modelio P0
    assert stats["by_status"] == {"new": 2, "in_progress": 1, "resolved": 1}
    page = site.admin().get("/dashboard").text
    assert re.search(r'stat-value">4</span><span class="stat-label">Iš viso klaidų', page)
    assert re.search(r'stat-value">2</span><span class="stat-label">Reikia administratoriaus peržiūros', page)
    assert "Nenustatyta" in page and d


def test_empty_database_renders_zero_statistics(site: RoutingSite) -> None:
    admin = site.admin()

    page = admin.get("/dashboard")

    assert page.status_code == 200 and 'stat-value">0</span><span class="stat-label">Iš viso klaidų' in page.text
    assert "Aktyvių programuotojų nėra" in page.text and "Pranešimų dar nėra." in page.text
    assert admin_statistics(site.db())["by_category"] == {}


def test_workload_counts_current_assignments(site: RoutingSite) -> None:
    r1, r2, r3 = (_cat_report(site, t, "ui") for t in ("A", "B", "C"))
    jonas = site.developer("jonas", ["ui"])
    site.developer("petras", ["ui", "security"])
    site.developer("isjungtas", ["ui"])
    site.change(change_active, site.user_id("isjungtas"), False)
    for rid in (r1, r2, r3):
        _claim(jonas, rid)
    _post(jonas, f"/developer/reports/{r2}/status", csrf_token=_token(jonas, r2), status="in_progress")
    _post(jonas, f"/developer/reports/{r3}/status", csrf_token=_token(jonas, r3), status="resolved")

    rows, total = developer_workload(site.db())

    assert total == 2
    assert [(r["username"], r["categories"], r["open_count"], r["in_progress"], r["resolved_now"]) for r in rows] == [
        ("jonas", "ui", 2, 1, 1), ("petras", "security,ui", 0, 0, 0)]
    page = site.admin().get("/dashboard").text
    assert "Dabartinis programuotojų darbo krūvis" in page and "isjungtas" not in page


def test_developer_statistics_only_cover_authorized_reports(site: RoutingSite) -> None:
    mine = _cat_report(site, "Mano", "ui")
    free = _cat_report(site, "Laisva", "ui")
    other = _cat_report(site, "Kito", "ui")
    _cat_report(site, "Svetima", "security")
    site.report("Neaiški")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])
    _claim(jonas, mine)
    _claim(petras, other)

    stats = developer_statistics(site.db(), site.user_id("jonas"))

    assert stats == {"total": 3, "free_open": 1, "mine_open": 1, "mine_resolved": 0, "mine_unconfirmed": 1}
    page = jonas.get("/developer/dashboard").text
    assert 'stat-value">3</span><span class="stat-label">Mano kategorijų klaidos' in page
    assert "Svetima" not in page and "Neaiški" not in page
    # Kortelės veda į realiai veikiantį filtrą su tuo pačiu skaičiumi.
    assert _ids(jonas.get("/developer/dashboard?assignment=unassigned&status=open").text) == {free}
    assert _ids(jonas.get("/developer/dashboard?assignment=mine&status=open").text) == {mine}


def test_attention_block_priorities_and_exclusions(site: RoutingSite) -> None:
    ids = {}
    for title, prio in (("mine_p0", "P0_critical"), ("free_p1", "P1_high"), ("free_p3", "P3_low"),
                        ("other_p0", "P0_critical"), ("mine_p2", "P2_medium"), ("free_none", None)):
        ids[title] = _cat_report(site, title, "ui")
        if prio:
            site.change(lambda conn, p=prio, i=ids[title]: (conn.execute(
                "UPDATE bug_reports SET priority_label = ? WHERE id = ?", (p, i)), conn.commit()))
    _cat_report(site, "svetima_p0", "security")
    jonas = site.developer("jonas", ["ui"])
    petras = site.developer("petras", ["ui"])
    for key in ("mine_p0", "mine_p2"):
        _claim(jonas, ids[key])
    _claim(petras, ids["other_p0"])

    rows = attention_reports(site.db(), site.user_id("jonas"))

    assert [r["title"] for r in rows] == ["mine_p0", "free_p1", "mine_p2", "free_p3", "free_none"]
    page = jonas.get("/developer/dashboard").text
    assert ids["other_p0"] not in _page_ids(page.split("Reikia dėmesio", 1)[1].split("</section>", 1)[0])


def test_tester_statistics_only_own_reports(site: RoutingSite) -> None:
    tomas = site.tester("tomas")
    ona = site.tester("ona")
    for title in ("Pirma", "Antra", "Trečia"):
        site.submit(tomas, title)
    site.submit(ona, "Onos")
    site.report("Svečio")
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET status = 'resolved' WHERE title = 'Antra'"),
                              conn.commit()))

    assert reporter_statistics(site.db(), site.user_id("tomas")) == {"total": 3, "new": 2, "in_progress": 0, "resolved": 1}
    page = tomas.get("/my/reports").text
    assert 'stat-value">3</span><span class="stat-label">Iš viso pateikta' in page
    assert "Onos" not in page and "Svečio" not in page and "Vidiniai komentarai" not in page


# --- Klaidų sąrašų paieška, filtrai, rikiavimas, puslapiavimas -----------------------------------


def test_report_search_by_id_title_and_description(site: RoutingSite) -> None:
    a = _cat_report(site, "Neveikia eksportas", "ui")
    b = _cat_report(site, "Kita klaida", "ui")
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET description = 'Lūžta CSV importas' WHERE id = ?",
                                           (b,)), conn.commit()))
    admin = site.admin()
    jonas = site.developer("jonas", ["ui"])

    for client, prefix in ((admin, "/dashboard/reports/"), (jonas, "/developer/reports/")):
        base = "/dashboard" if client is admin else "/developer/dashboard"
        assert _ids(client.get(f"{base}?q=%23{b}").text, prefix) == {b}
        assert _ids(client.get(f"{base}?q={a}").text, prefix) == {a}
        assert _ids(client.get(f"{base}?q=EKSPORTAS").text, prefix) == {a}
        assert _ids(client.get(f"{base}?q=csv").text, prefix) == {b}


def test_developer_search_by_id_cannot_reveal_foreign_report(site: RoutingSite) -> None:
    foreign = _cat_report(site, "Slapta saugumo klaida", "security")
    jonas = site.developer("jonas", ["ui"])

    page = jonas.get(f"/developer/dashboard?q=%23{foreign}").text

    assert "Rasta pranešimų: <strong>0</strong>" in page and "Slapta" not in page


def test_priority_sort_puts_unset_last_and_ties_are_stable(site: RoutingSite) -> None:
    ids = {}
    for title, prio in (("p3", "P3_low"), ("none1", None), ("p0", "P0_critical"), ("p1a", "P1_high"),
                        ("p1b", "P1_high"), ("none2", None)):
        ids[title] = _cat_report(site, title, "ui")
        _set_created(site, ids[title], "2026-01-01T10:00:00+00:00")  # vienodos datos
        if prio:
            site.change(lambda conn, p=prio, i=ids[title]: (conn.execute(
                "UPDATE bug_reports SET priority_label = ? WHERE id = ?", (p, i)), conn.commit()))
    conn = site.db()

    high = [r["title"] for r in query_bug_reports(conn, ReportFilters(), sort="priority_high").items]
    low = [r["title"] for r in query_bug_reports(conn, ReportFilters(), sort="priority_low").items]
    newest = [r["title"] for r in query_bug_reports(conn, ReportFilters(), sort="newest").items]
    oldest = [r["title"] for r in query_bug_reports(conn, ReportFilters(), sort="oldest").items]

    assert high == ["p0", "p1b", "p1a", "p3", "none2", "none1"]
    assert low == ["p3", "p1b", "p1a", "p0", "none2", "none1"]
    assert newest == ["none2", "p1b", "p1a", "p0", "none1", "p3"] and oldest == newest[::-1]


def test_report_pagination_preserves_filters(site: RoutingSite) -> None:
    ids = [_cat_report(site, f"UI klaida {n:02d}", "ui") for n in range(30)]
    _cat_report(site, "Saugumo klaida", "security")
    admin = site.admin()

    first = admin.get("/dashboard?category=ui&sort=oldest").text
    second = admin.get("/dashboard?category=ui&sort=oldest&page=2").text
    too_far = admin.get("/dashboard?category=ui&sort=oldest&page=999").text

    assert "Rasta pranešimų: <strong>30</strong>" in first and "Puslapis <strong>1</strong> iš 2" in first
    assert _ids(first, "/dashboard/reports/") == set(ids[:25])
    assert 'href="/dashboard?category=ui&amp;sort=oldest&amp;page=2"' in first
    assert _ids(second, "/dashboard/reports/") == set(ids[25:])
    assert _ids(too_far, "/dashboard/reports/") == set(ids[25:])  # per didelis -> paskutinis
    for bad in ("abc", "-5", "0"):
        assert _ids(admin.get(f"/dashboard?category=ui&sort=oldest&page={bad}").text, "/dashboard/reports/") == set(ids[:25])


def test_admin_classification_and_assignment_filters(site: RoutingSite) -> None:
    confirmed = site.report("Patvirtinta", confirmed="ui")  # trys žymos per RoutingSite
    free = site.report("Laisva")
    _predict(site, free, "ui")
    taken = site.report("Užimta")
    _predict(site, taken, "ui")
    jonas = site.developer("jonas", ["ui"])
    _claim(jonas, taken)
    admin = site.admin()

    assert _ids(admin.get("/dashboard?classification=confirmed").text, "/dashboard/reports/") == {confirmed}
    assert _ids(admin.get("/dashboard?classification=unconfirmed").text, "/dashboard/reports/") == {free, taken}
    assert _ids(admin.get("/dashboard?assignment=assigned").text, "/dashboard/reports/") == {taken}
    assert _ids(admin.get("/dashboard?assignment=unassigned&status=open").text, "/dashboard/reports/") == {confirmed, free}
    assert "Neteisinga filtro reikšmė" in admin.get("/dashboard?assignment=mine").text  # tik programuotojui


def test_recent_indicator_only_for_last_24_hours(site: RoutingSite) -> None:
    fresh = site.report("Šviežia")
    old = site.report("Sena")
    _set_created(site, old, "2020-01-01T00:00:00+00:00")

    page = site.admin().get("/dashboard").text
    rows = {int(i): cell for i, cell in re.findall(r'href="/dashboard/reports/(\d+)">(.*?)</td>', page, flags=re.S)}

    assert "Nauja (24 val.)" in rows[fresh] and "Nauja (24 val.)" not in rows[old]


def test_tester_search_status_filter_and_pagination(site: RoutingSite) -> None:
    tomas = site.tester("tomas")
    for n in range(27):
        site.submit(tomas, f"Pranešimas {n:02d}")
    site.submit(site.tester("ona"), "Pranešimas onos")
    own_ids = [r[0] for r in site.query("SELECT id FROM bug_reports WHERE reporter_user_id = ? ORDER BY id",
                                         (site.user_id("tomas"),))]
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET description = 'unikalus-tekstas' WHERE id = ?",
                                           (own_ids[0],)), conn.commit()))

    first = tomas.get("/my/reports").text
    assert "Rasta pranešimų: <strong>27</strong>" in first and "Puslapis <strong>1</strong> iš 2" in first
    assert len(_page_ids(first, "/my/reports/")) == 25
    assert _page_ids(tomas.get(f"/my/reports?q=%23{own_ids[3]}").text, "/my/reports/") == {own_ids[3]}
    assert "Rasta pranešimų: <strong>0</strong>" in tomas.get("/my/reports?q=unikalus-tekstas").text  # be aprašymo
    assert "Pranešimas onos" not in tomas.get("/my/reports?q=onos").text
    site.change(lambda conn: (conn.execute("UPDATE bug_reports SET status = 'resolved' WHERE id = ?", (own_ids[1],)),
                              conn.commit()))
    assert _page_ids(tomas.get("/my/reports?status=resolved").text, "/my/reports/") == {own_ids[1]}
    oldest = tomas.get("/my/reports?sort=oldest").text
    assert oldest.index(f"/my/reports/{own_ids[0]}\"") < oldest.index(f"/my/reports/{own_ids[1]}\"")


# --- Naudotojų paieška, filtrai, rikiavimas, puslapiavimas -----------------------------------------


def _bulk_users(site: RoutingSite, rows: list[tuple]) -> None:
    """Greitas sintetinių naudotojų įrašymas (be PBKDF2) – tik testinei DB."""
    site.change(lambda conn: (conn.executemany(
        "INSERT INTO users (username, email, password_hash, role, is_active, created_at, updated_at)"
        " VALUES (?, ?, 'x', ?, ?, ?, ?)", [(u, e, r, a, c, c) for u, e, r, a, c in rows]), conn.commit()))


def test_user_search_filters_and_sorting(site: RoutingSite) -> None:
    _bulk_users(site, [
        ("Jonas_P", "jonas@imone.lt", "tester", 1, "2026-01-01T00:00:00+00:00"),
        ("jonasx", "kitas@imone.lt", "developer", 0, "2026-01-02T00:00:00+00:00"),
        ("petras", "petras%100@imone.lt", "developer", 1, "2026-01-03T00:00:00+00:00"),
        ("ona", "ona@kita.lt", "admin", 1, "2026-01-04T00:00:00+00:00"),
    ])
    conn = site.db()

    def names(**kwargs) -> list[str]:
        return [u.username for u in query_users(conn, **kwargs).items]

    assert names(search="JONAS") == ["jonasx", "Jonas_P"]
    assert names(search="jonas@imone.lt") == ["Jonas_P"]
    assert names(search="s_p") == ["Jonas_P"]  # `_` – raidiškai, ne bet kuris simbolis
    assert names(search="s%1") == ["petras"]  # `%` – raidiškai
    assert names(search="%") == ["petras"]
    assert names(role="developer") == ["petras", "jonasx"]
    assert names(role="developer", active="inactive") == ["jonasx"]
    assert names(active="active", sort="name_asc") == ["Jonas_P", "ona", "petras"]
    assert names(sort="name_desc") == ["petras", "ona", "jonasx", "Jonas_P"]
    assert names(sort="oldest") == ["Jonas_P", "jonasx", "petras", "ona"]
    assert names(search="' OR 1=1 --") == []
    assert names(search="x'); DROP TABLE users; --") == []
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4
    assert names(role="superadmin") == names()  # neleistina reikšmė ignoruojama


def test_users_page_pagination_and_context_after_action(site: RoutingSite) -> None:
    admin = site.admin()
    _bulk_users(site, [(f"darbuotojas{n:03d}", f"d{n}@imone.lt", "tester", 1,
                        f"2026-02-01T00:{n // 60:02d}:{n % 60:02d}+00:00") for n in range(60)])

    page2 = admin.get("/admin/users?q=darbuotojas&role=tester&sort=name_asc&page=2")
    assert page2.status_code == 200
    assert "Rasta naudotojų: <strong>60</strong>" in page2.text and "Puslapis <strong>2</strong> iš 3" in page2.text
    assert "darbuotojas025" in page2.text and "darbuotojas024" not in page2.text and "darbuotojas050" not in page2.text
    assert 'href="/admin/users?q=darbuotojas&amp;role=tester&amp;sort=name_asc&amp;page=3"' in page2.text
    for bad in ("x", "-1", "100000"):
        assert admin.get(f"/admin/users?q=darbuotojas&page={bad}").status_code == 200

    target = site.user_id("darbuotojas030")
    return_query = re.search(r'name="return_query" value="([^"]*)"', page2.text).group(1).replace("&amp;", "&")
    response = admin.post(f"/admin/users/{target}/role", follow_redirects=False, data={
        "role": "developer", "csrf_token": csrf_token(admin, "/admin/users"), "return_query": return_query})

    assert response.status_code == 303
    assert response.headers["location"] == "/admin/users?q=darbuotojas&role=tester&sort=name_asc&page=2&message=role"
    after = admin.get(response.headers["location"]).text
    assert "nebeatitinka pasirinktų filtrų" in after and "darbuotojas030" not in after
    assert "Rasta naudotojų: <strong>59</strong>" in after
    # Suklastotas return_query neperadresuoja kitur.
    evil = admin.post(f"/admin/users/{target}/role", follow_redirects=False, data={
        "role": "tester", "csrf_token": csrf_token(admin, "/admin/users"),
        "return_query": "q=x&page=//evil.example&next=https://evil.example"})
    assert evil.headers["location"].startswith("/admin/users?q=x&message=role")


def test_users_page_keeps_last_admin_protection_and_hides_hashes(site: RoutingSite) -> None:
    admin = site.admin()
    page = admin.get(f"/admin/users?q={TEST_USERNAME}").text
    assert "Savo rolės ir aktyvumo keisti negalite" in page
    for (password_hash,) in site.query("SELECT password_hash FROM users"):
        assert password_hash not in page
    site.tester("tomas")
    site.change(set_role, "tomas", "developer")
    assert "Programuotojas" in admin.get("/admin/users?role=developer").text


# --- Didelis sintetinis rinkinys (1000 naudotojų, 1000 klaidų) --------------------------------------


def test_large_synthetic_dataset_consistency(site: RoutingSite) -> None:
    roles = ("tester", "developer", "admin")
    _bulk_users(site, [(f"vartotojas{n:04d}", f"v{n:04d}@{'imone' if n % 2 else 'kita'}.lt", roles[n % 3],
                        0 if n % 7 == 0 else 1, f"2026-03-{1 + n % 28:02d}T00:00:{n % 60:02d}+00:00")
                       for n in range(1000)])
    dev_id = site.query("SELECT id FROM users WHERE username = 'vartotojas0001'")[0][0]  # developer, aktyvus
    site.change(lambda conn: (conn.execute(
        "INSERT INTO developer_categories (user_id, category_label, created_at) VALUES (?, 'ui', 't'), (?, 'security', 't')",
        (dev_id, dev_id)), conn.commit()))
    categories = ("ui", "security", "backend_api", "other", None)
    priorities = ("P0_critical", "P1_high", "P2_medium", "P3_low", None)
    statuses = ("new", "in_progress", "resolved")
    rows = [(f"Sintetinė klaida {n:04d}", f"Aprašymas {n}", statuses[n % 3], categories[n % 5],
             priorities[(n // 5) % 5], f"2026-04-01T{n % 24:02d}:00:00+00:00", dev_id if n % 11 == 0 and categories[n % 5] in ("ui", "security") else None)
            for n in range(1000)]
    site.change(lambda conn: (conn.executemany(
        "INSERT INTO bug_reports (title, description, status, category_label, priority_label, created_at, updated_at,"
        " assigned_user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(t, d, s, c, p, cr, cr, a) for t, d, s, c, p, cr, a in rows]),
        conn.commit()))
    conn = site.db()

    # Naudotojai: paieška, filtrai, puslapiavimas – lyginama su Python skaičiavimu.
    result = query_users(conn, search="@imone.lt", role="developer", active="active", page=3)
    expected = [n for n in range(1000) if n % 2 and n % 3 == 1 and n % 7 != 0]
    assert result.total == len(expected) and result.pages == -(-len(expected) // 25) and len(result.items) == 25
    assert len(query_users(conn, page=40).items) == 25 and query_users(conn, page=41).page == 40  # per didelis -> paskutinis

    # Klaidos: statistika atitinka sąrašų bendrus skaičius.
    stats = admin_statistics(conn)
    assert stats["totals"]["total"] == 1000
    assert sum(stats["by_category"].values()) == sum(stats["by_priority"].values()) == 1000
    assert stats["by_category"][None] == 200 and stats["by_category"]["other"] == 200
    assert stats["totals"]["review"] == 400  # `other` + nenustatyta
    assert query_bug_reports(conn, ReportFilters(routing="review")).total == stats["totals"]["review"]
    for status in statuses:
        assert query_bug_reports(conn, ReportFilters(status=status)).total == stats["by_status"][status]
    high = query_bug_reports(conn, ReportFilters(), sort="priority_high", page=40)
    assert high.page == 40 and all(r["priority_rank"] is None for r in high.items)

    # Programuotojas: tik jo kategorijos (ui + security = 400), skaičiai sutampa su sąrašo filtrais.
    dstats = developer_statistics(conn, dev_id)
    assert dstats["total"] == 400 == query_bug_reports(conn, ReportFilters(), developer_id=dev_id).total
    mine_open = query_bug_reports(conn, ReportFilters(assignment="mine", status="open"), developer_id=dev_id)
    assert dstats["mine_open"] == mine_open.total > 0
    assert all(r["routed_category"] in ("ui", "security") for r in mine_open.items)
    assert query_bug_reports(conn, ReportFilters(search="Sintetinė klaida 0003"), developer_id=dev_id).total == 0
    conn.close()


def test_pagination_helper_edge_cases() -> None:
    assert [parse_page(v) for v in ("3", "-1", "0", "x", None, "  2 ")] == [3, 1, 1, 1, 1, 2]
    assert (Page.build(0, 5).page, Page.build(0, 5).pages) == (1, 1)
    page = Page.build(51, 99)
    assert (page.page, page.pages, page.offset, page.first_index, page.last_index) == (3, 3, 50, 51, 51)


def test_category_change_clears_assignment_even_with_both_specializations(site: RoutingSite) -> None:
    report_id = site.report("Klaida")
    _predict(site, report_id, "backend_api", "P2_medium", "low")
    both = site.developer("abu", ["backend_api", "database_data"])
    _claim(both, report_id)

    _classify(both, report_id, reason="Iš tiesų duomenų bazė", category_label="database_data")

    assert _assignee(site, report_id) is None
    assert both.get(f"/developer/reports/{report_id}").status_code == 200  # specializacija išlieka
    assert _actions(site, report_id) == ["claimed", "category_changed", "assignment_cleared"]
