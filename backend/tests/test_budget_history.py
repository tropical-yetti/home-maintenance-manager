from datetime import date

import pytest
from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _history(from_, to):
    return client.get(f"/api/budget/history?from={from_.isoformat()}&to={to.isoformat()}").json()


def _category(history, category):
    return next((c for c in history["by_category"] if c["category"] == category), None)


def _make_asset(**overrides):
    payload = {"name": "Test asset", **overrides}
    return client.post("/api/assets", json=payload).json()


def _make_plan(asset_id, **overrides):
    payload = {"asset_id": asset_id, "sku": None, "name": "Test plan", "description": None, **overrides}
    return client.post("/api/maintenance-plans", json=payload).json()


def _make_work_order(asset_id, **overrides):
    if isinstance(overrides.get("performed_at"), date):
        overrides["performed_at"] = overrides["performed_at"].isoformat()
    payload = {
        "asset_id": asset_id,
        "work_type": "preventive",
        "performed_at": date.today().isoformat(),
        "description": "Test work order",
        "cost": "0.00",
        **overrides,
    }
    return client.post("/api/work-orders", json=payload).json()


# A historical window far from "today" (every other test's default performed_at) so
# work orders created here can't be contaminated by, or mistaken for, other tests'.
QUARANTINE_START = date(1999, 1, 1)
QUARANTINE_END = date(1999, 12, 31)


def test_history_sums_work_order_costs_in_range_by_category():
    asset = _make_asset(category="history_cat_realized")
    _make_work_order(asset["id"], work_type="preventive", performed_at=date(1999, 3, 10), cost="40.00")
    _make_work_order(asset["id"], work_type="corrective", performed_at=date(1999, 6, 1), cost="60.00")

    history = _history(QUARANTINE_START, QUARANTINE_END)
    category = _category(history, "history_cat_realized")

    assert category is not None
    assert category["realized"] == "100.00"


def test_history_excludes_work_orders_outside_the_range():
    asset = _make_asset(category="history_cat_outside")
    _make_work_order(asset["id"], performed_at=date(1999, 6, 1), cost="50.00")
    _make_work_order(asset["id"], performed_at=date(1998, 12, 31), cost="999.00")  # just before
    _make_work_order(asset["id"], performed_at=date(2000, 1, 1), cost="999.00")  # just after

    history = _history(QUARANTINE_START, QUARANTINE_END)
    category = _category(history, "history_cat_outside")

    assert category["realized"] == "50.00"


def test_history_estimated_scales_linearly_with_period_length():
    asset = _make_asset(category="history_cat_estimate")
    _make_plan(asset["id"], interval_months=1, estimated_cost="30.00")

    short_period = _history(date.today(), date.today() + relativedelta(days=29))
    long_period = _history(date.today(), date.today() + relativedelta(days=59))

    short_estimate = float(_category(short_period, "history_cat_estimate")["estimated"])
    long_estimate = float(_category(long_period, "history_cat_estimate")["estimated"])

    assert long_estimate == pytest.approx(short_estimate * 2, rel=0.05)
    assert short_estimate > 0


def test_history_variance_is_realized_minus_estimated():
    asset = _make_asset(category="history_cat_variance")
    _make_plan(asset["id"], interval_months=1, estimated_cost="20.00")
    _make_work_order(asset["id"], performed_at=date(1999, 5, 1), cost="75.00")

    history = _history(QUARANTINE_START, QUARANTINE_END)
    category = _category(history, "history_cat_variance")

    expected_variance = round(float(category["realized"]) - float(category["estimated"]), 2)
    assert float(category["variance"]) == pytest.approx(expected_variance, abs=0.01)


def test_history_totals_equal_the_sum_of_by_category_entries():
    history = _history(QUARANTINE_START, QUARANTINE_END)

    expected_realized = sum(float(c["realized"]) for c in history["by_category"])
    expected_estimated = sum(float(c["estimated"]) for c in history["by_category"])

    assert float(history["realized"]) == pytest.approx(expected_realized, abs=0.01)
    assert float(history["estimated"]) == pytest.approx(expected_estimated, abs=0.01)
    assert float(history["variance"]) == pytest.approx(expected_realized - expected_estimated, abs=0.01)


def test_history_rejects_a_to_date_before_from():
    response = client.get(
        f"/api/budget/history?from={QUARANTINE_END.isoformat()}&to={QUARANTINE_START.isoformat()}"
    )
    assert response.status_code == 400


def test_history_echoes_the_requested_period_and_its_length_in_months():
    history = _history(QUARANTINE_START, QUARANTINE_END)

    assert history["period_start"] == QUARANTINE_START.isoformat()
    assert history["period_end"] == QUARANTINE_END.isoformat()
    # 365 days / ~30.44-day average month.
    assert float(history["months"]) == pytest.approx(11.99, abs=0.1)
