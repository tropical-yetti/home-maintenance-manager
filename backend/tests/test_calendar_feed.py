from datetime import date

from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _feed():
    response = client.get("/api/calendar/feed.ics")
    return response


def _make_asset(**overrides):
    payload = {"name": "Test asset", **overrides}
    return client.post("/api/assets", json=payload).json()


def _make_plan(asset_id, **overrides):
    payload = {"asset_id": asset_id, "sku": None, "name": "Test plan", "description": None, **overrides}
    return client.post("/api/maintenance-plans", json=payload).json()


def _perform_plan(asset_id, plan_id, performed_at):
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset_id,
            "maintenance_plan_id": plan_id,
            "work_type": "preventive",
            "performed_at": performed_at.isoformat(),
            "description": "Performed",
        },
    )


def test_feed_has_the_icalendar_content_type_and_envelope():
    response = _feed()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.text.startswith("BEGIN:VCALENDAR\r\n")
    assert response.text.rstrip("\r\n").endswith("END:VCALENDAR")


def test_feed_includes_a_vevent_for_a_plan_with_a_next_due_at():
    asset = _make_asset(name="Water heater")
    plan = _make_plan(asset["id"], name="Anode check", interval_months=6)
    last_performed = date.today() - relativedelta(months=1)
    _perform_plan(asset["id"], plan["id"], last_performed)
    expected_due = last_performed + relativedelta(months=6)

    text = _feed().text

    assert f"UID:maintenance-plan-{plan['id']}@home-maintenance-manager.local" in text
    assert f"DTSTART;VALUE=DATE:{expected_due.strftime('%Y%m%d')}" in text
    assert "SUMMARY:Maintenance due: Anode check (Water heater)" in text


def test_feed_excludes_meter_only_plans():
    asset = _make_asset(category="vehicle")
    plan = _make_plan(asset["id"], interval_meter=10000)

    text = _feed().text

    assert f"UID:maintenance-plan-{plan['id']}@" not in text


def test_feed_excludes_plans_never_performed():
    asset = _make_asset()
    plan = _make_plan(asset["id"], interval_months=6)

    text = _feed().text

    assert f"UID:maintenance-plan-{plan['id']}@" not in text


def test_feed_excludes_plans_on_non_active_assets():
    asset = _make_asset(status="retired")
    plan = _make_plan(asset["id"], interval_months=1)
    _perform_plan(asset["id"], plan["id"], date.today())

    text = _feed().text

    assert f"UID:maintenance-plan-{plan['id']}@" not in text


def test_feed_includes_a_vevent_for_an_active_asset_s_warranty_expiry():
    asset = _make_asset(name="Dishwasher", warranty_expiry_date="2030-05-15")

    text = _feed().text

    assert f"UID:asset-warranty-{asset['id']}@home-maintenance-manager.local" in text
    assert "DTSTART;VALUE=DATE:20300515" in text
    assert "SUMMARY:Warranty expires: Dishwasher" in text


def test_feed_excludes_assets_without_a_warranty_expiry_date():
    asset = _make_asset()

    text = _feed().text

    assert f"UID:asset-warranty-{asset['id']}@" not in text


def test_feed_excludes_warranty_for_non_active_assets():
    asset = _make_asset(status="retired", warranty_expiry_date="2030-05-15")

    text = _feed().text

    assert f"UID:asset-warranty-{asset['id']}@" not in text


def test_feed_escapes_commas_and_semicolons_in_names():
    _make_asset(name="Stove, Oven; Range", warranty_expiry_date="2030-01-01")

    text = _feed().text

    assert "Stove\\, Oven\\; Range" in text


def test_feed_folds_a_long_content_line():
    long_name = "A" * 120
    asset = _make_asset(name=long_name)
    plan = _make_plan(asset["id"], name="B" * 60, interval_months=1)
    _perform_plan(asset["id"], plan["id"], date.today())

    text = _feed().text

    assert "\r\n " in text  # at least one folded continuation line exists
    # Undoing the fold (removing each continuation's "\r\n " marker) must recover the
    # full, uninterrupted name — proving the fold didn't corrupt the content itself.
    assert long_name in text.replace("\r\n ", "")
