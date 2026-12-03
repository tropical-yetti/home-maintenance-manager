from datetime import date

import pytest
from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _forecast(months=12):
    return client.get(f"/api/budget/forecast?months={months}").json()


def _occurrences_for_plan(forecast, plan_id):
    return [due for month in forecast for due in month["due"] if due["maintenance_plan_id"] == plan_id]


def _month_bucket(forecast, month_str):
    return next(m for m in forecast if m["month"] == month_str)


def _make_asset(**overrides):
    payload = {"name": "Test asset", **overrides}
    return client.post("/api/assets", json=payload).json()


def _make_plan(asset_id, **overrides):
    payload = {"asset_id": asset_id, "sku": None, "name": "Test plan", "description": None, **overrides}
    return client.post("/api/maintenance-plans", json=payload).json()


def _make_work_order(asset_id, **overrides):
    payload = {
        "asset_id": asset_id,
        "work_type": "preventive",
        "performed_at": date.today().isoformat(),
        "description": "Test work order",
        **overrides,
    }
    return client.post("/api/work-orders", json=payload).json()


def _perform_plan(asset_id, plan_id, performed_at):
    """Logs a work order against the plan so its last_performed_at (and thus
    next_due_at) is set to a known date. Uses work_type="corrective" purely as
    bookkeeping — performing any work order against a plan resets its cycle
    regardless of work_type (see work_orders.py's _apply_plan_and_meter_effects),
    and corrective costs are excluded from the preventive-history cost average
    (_plan_effective_cost), so this helper's own 0.00 cost never pollutes a
    plan's estimated_cost fallback."""
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset_id,
            "maintenance_plan_id": plan_id,
            "work_type": "corrective",
            "performed_at": performed_at.isoformat(),
            "description": "Performed",
        },
    )


def test_forecast_places_a_plan_due_this_month_in_the_current_month():
    asset = _make_asset(name="Water heater")
    plan = _make_plan(asset["id"], name="Anode check", interval_months=6, estimated_cost="80.00")
    _perform_plan(asset["id"], plan["id"], date.today() - relativedelta(months=6))

    # months=1 keeps the window to just the current month, since the plan's 6-month
    # cadence would otherwise also recur once more within a wider window.
    forecast = _forecast(months=1)
    this_month = date.today().strftime("%Y-%m")
    occurrences = _occurrences_for_plan(forecast, plan["id"])

    assert len(occurrences) == 1
    assert occurrences[0]["expected_cost"] == "80.00"
    assert occurrences[0]["has_estimate"] is True
    assert occurrences[0]["plan_name"] == "Anode check"
    assert occurrences[0]["asset_name"] == "Water heater"
    bucket = _month_bucket(forecast, this_month)
    assert occurrences[0] in bucket["due"]


def test_forecast_projects_recurring_occurrences_within_the_window():
    asset = _make_asset()
    plan = _make_plan(asset["id"], interval_months=3, estimated_cost="30.00")
    _perform_plan(asset["id"], plan["id"], date.today())  # next due in 3 months

    forecast = _forecast(months=12)
    occurrences = _occurrences_for_plan(forecast, plan["id"])

    # Due at +3, +6, +9, +12 months, but the window only covers the next 12 months
    # (indices 0-11), so +12 falls just outside it.
    assert len(occurrences) == 3


def test_forecast_clamps_an_overdue_plan_into_the_current_month_only():
    asset = _make_asset()
    plan = _make_plan(asset["id"], interval_months=6, estimated_cost="10.00")
    # last performed 11 months ago, interval 6 -> next_due_at is 5 months overdue.
    _perform_plan(asset["id"], plan["id"], date.today() - relativedelta(months=11))

    forecast = _forecast(months=12)
    this_month = date.today().strftime("%Y-%m")
    months_with_this_plan = [
        month["month"]
        for month in forecast
        if any(due["maintenance_plan_id"] == plan["id"] for due in month["due"])
    ]

    # Clamped into the current month (not one entry per missed interval), then the
    # next regular occurrence 6 months later, both within the 12-month window.
    assert months_with_this_plan == [this_month, (date.today() + relativedelta(months=6)).strftime("%Y-%m")]


def test_forecast_excludes_meter_only_plans():
    asset = _make_asset(category="vehicle")
    plan = _make_plan(asset["id"], interval_meter=10000)

    forecast = _forecast()
    assert _occurrences_for_plan(forecast, plan["id"]) == []


def test_forecast_excludes_plans_never_performed():
    asset = _make_asset()
    plan = _make_plan(asset["id"], interval_months=6)

    forecast = _forecast()
    assert _occurrences_for_plan(forecast, plan["id"]) == []


def test_forecast_excludes_plans_on_non_active_assets():
    asset = _make_asset(status="retired")
    plan = _make_plan(asset["id"], interval_months=1, estimated_cost="10.00")
    _perform_plan(asset["id"], plan["id"], date.today())

    forecast = _forecast()
    assert _occurrences_for_plan(forecast, plan["id"]) == []


def test_forecast_falls_back_to_preventive_history_and_flags_no_estimate():
    asset = _make_asset()
    plan_with_history = _make_plan(asset["id"], name="Has history", interval_months=1)
    _make_work_order(asset["id"], maintenance_plan_id=plan_with_history["id"], cost="40.00")
    _make_work_order(asset["id"], maintenance_plan_id=plan_with_history["id"], cost="60.00")
    _perform_plan(asset["id"], plan_with_history["id"], date.today())

    plan_without_estimate = _make_plan(asset["id"], name="No estimate", interval_months=1)
    _perform_plan(asset["id"], plan_without_estimate["id"], date.today())

    forecast = _forecast()

    with_history = _occurrences_for_plan(forecast, plan_with_history["id"])[0]
    assert with_history["expected_cost"] == "50.00"
    assert with_history["has_estimate"] is True

    without_estimate = _occurrences_for_plan(forecast, plan_without_estimate["id"])[0]
    assert without_estimate["expected_cost"] == "0.00"
    assert without_estimate["has_estimate"] is False


def test_forecast_month_total_is_the_sum_of_that_month_s_due_entries():
    forecast = _forecast()
    for month in forecast:
        expected_total = sum(float(due["expected_cost"]) for due in month["due"])
        assert float(month["total"]) == pytest.approx(expected_total, abs=0.01)


def test_forecast_returns_exactly_the_requested_number_of_months_in_order():
    forecast = _forecast(months=6)
    assert len(forecast) == 6

    expected = date.today().replace(day=1)
    for month in forecast:
        assert month["month"] == expected.strftime("%Y-%m")
        expected = expected + relativedelta(months=1)
