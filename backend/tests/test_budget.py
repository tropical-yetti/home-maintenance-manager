from datetime import date

import pytest
from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _summary():
    return client.get("/api/budget/summary").json()


def _category_totals(summary, category):
    entry = next((c for c in summary["by_category"] if c["category"] == category), None)
    if entry is None:
        return {"capex_mensal": 0.0, "opex_prev": 0.0, "buffer_opex": 0.0, "total": 0.0}
    return {k: float(entry[k]) for k in ("capex_mensal", "opex_prev", "buffer_opex", "total")}


def _make_asset(**overrides):
    payload = {"name": "Test asset", **overrides}
    return client.post("/api/assets", json=payload).json()


def _make_plan(asset_id, **overrides):
    payload = {"asset_id": asset_id, "sku": None, "name": "Test plan", "description": None, **overrides}
    return client.post("/api/maintenance-plans", json=payload).json()


def _make_work_order(asset_id, **overrides):
    payload = {
        "asset_id": asset_id,
        "work_type": "corrective",
        "performed_at": date.today().isoformat(),
        "description": "Test work order",
        **overrides,
    }
    return client.post("/api/work-orders", json=payload).json()


def test_capex_amortizes_replacement_value_minus_residual_over_useful_life():
    before = _summary()
    _make_asset(replacement_value="1200.00", residual_value="0.00", useful_life_months=24)
    after = _summary()

    assert float(after["capex_mensal"]) - float(before["capex_mensal"]) == pytest.approx(50.00)
    assert float(after["total"]) - float(before["total"]) == pytest.approx(50.00)


def test_capex_falls_back_to_purchase_value_when_replacement_value_unset():
    before = _summary()
    _make_asset(purchase_value="600.00", residual_value="0.00", useful_life_months=12)
    after = _summary()

    assert float(after["capex_mensal"]) - float(before["capex_mensal"]) == pytest.approx(50.00)


def test_capex_subtracts_residual_value_before_dividing():
    before = _summary()
    _make_asset(replacement_value="1000.00", residual_value="100.00", useful_life_months=18)
    after = _summary()

    assert float(after["capex_mensal"]) - float(before["capex_mensal"]) == pytest.approx(50.00)


def test_capex_excludes_and_flags_asset_without_useful_life_months():
    before = _summary()
    asset = _make_asset(name="No life estimate", purchase_value="600.00")
    after = _summary()

    assert float(after["capex_mensal"]) - float(before["capex_mensal"]) == pytest.approx(0.0)
    assert asset["name"] in after["assets_without_estimate"]


def test_capex_excludes_and_flags_asset_without_any_value():
    before = _summary()
    asset = _make_asset(name="No value estimate", useful_life_months=24)
    after = _summary()

    assert float(after["capex_mensal"]) - float(before["capex_mensal"]) == pytest.approx(0.0)
    assert asset["name"] in after["assets_without_estimate"]


def test_capex_excludes_non_active_assets_entirely():
    before = _summary()
    asset = _make_asset(
        name="Retired asset",
        status="retired",
        replacement_value="1200.00",
        useful_life_months=24,
    )
    after = _summary()

    assert float(after["capex_mensal"]) - float(before["capex_mensal"]) == pytest.approx(0.0)
    assert asset["name"] not in after["assets_without_estimate"]


def test_opex_prev_uses_estimated_cost_when_set():
    asset = _make_asset()
    before = _summary()
    _make_plan(asset["id"], estimated_cost="120.00", interval_months=12)
    after = _summary()

    assert float(after["opex_prev"]) - float(before["opex_prev"]) == pytest.approx(10.00)


def test_opex_prev_falls_back_to_preventive_work_order_average_excluding_corrective():
    asset = _make_asset()
    plan = _make_plan(asset["id"], interval_months=6)
    before = _summary()
    _make_work_order(asset["id"], maintenance_plan_id=plan["id"], work_type="preventive", cost="30.00")
    _make_work_order(asset["id"], maintenance_plan_id=plan["id"], work_type="preventive", cost="50.00")
    _make_work_order(asset["id"], maintenance_plan_id=plan["id"], work_type="corrective", cost="1000.00")
    after = _summary()

    # Average of the two preventive costs (30, 50) = 40, / 6 months = 6.666...
    assert float(after["opex_prev"]) - float(before["opex_prev"]) == pytest.approx(40 / 6, abs=0.02)


def test_opex_prev_falls_back_to_zero_and_flags_plan_with_no_estimate_or_history():
    asset = _make_asset()
    before = _summary()
    plan = _make_plan(asset["id"], name="No estimate plan", interval_months=12)
    after = _summary()

    assert float(after["opex_prev"]) - float(before["opex_prev"]) == pytest.approx(0.0)
    assert plan["name"] in after["plans_without_estimate"]


def test_opex_prev_excludes_meter_only_plan_without_flagging_it():
    asset = _make_asset()
    before = _summary()
    plan = _make_plan(asset["id"], name="Meter-only plan", interval_meter=10000)
    after = _summary()

    assert float(after["opex_prev"]) - float(before["opex_prev"]) == pytest.approx(0.0)
    assert plan["name"] not in after["plans_without_estimate"]


def test_opex_prev_excludes_plans_for_non_active_assets():
    asset = _make_asset(status="retired")
    before = _summary()
    _make_plan(asset["id"], estimated_cost="120.00", interval_months=12)
    after = _summary()

    assert float(after["opex_prev"]) - float(before["opex_prev"]) == pytest.approx(0.0)


def test_buffer_opex_is_one_twelfth_of_recent_corrective_costs():
    asset = _make_asset()
    before = _summary()
    _make_work_order(asset["id"], work_type="corrective", cost="120.00")
    _make_work_order(asset["id"], work_type="corrective", cost="240.00")
    after = _summary()

    assert float(after["buffer_opex"]) - float(before["buffer_opex"]) == pytest.approx(30.00)


def test_buffer_opex_excludes_corrective_work_orders_older_than_12_months():
    asset = _make_asset()
    before = _summary()
    old_date = (date.today() - relativedelta(months=13)).isoformat()
    _make_work_order(asset["id"], work_type="corrective", cost="1200.00", performed_at=old_date)
    after = _summary()

    assert float(after["buffer_opex"]) - float(before["buffer_opex"]) == pytest.approx(0.0)


def test_buffer_opex_excludes_preventive_work_orders():
    asset = _make_asset()
    before = _summary()
    _make_work_order(asset["id"], work_type="preventive", cost="500.00")
    after = _summary()

    assert float(after["buffer_opex"]) - float(before["buffer_opex"]) == pytest.approx(0.0)


def test_buffer_opex_excludes_corrective_work_orders_on_non_active_assets():
    asset = _make_asset(status="retired")
    before = _summary()
    _make_work_order(asset["id"], work_type="corrective", cost="1200.00")
    after = _summary()

    assert float(after["buffer_opex"]) - float(before["buffer_opex"]) == pytest.approx(0.0)


def test_by_category_breaks_down_capex_opex_and_buffer_contributions():
    before = _category_totals(_summary(), "building")
    asset = _make_asset(category="building", replacement_value="2400.00", useful_life_months=24)
    _make_plan(asset["id"], estimated_cost="60.00", interval_months=12)
    _make_work_order(asset["id"], work_type="corrective", cost="120.00")
    after = _category_totals(_summary(), "building")

    assert after["capex_mensal"] - before["capex_mensal"] == pytest.approx(100.00)
    assert after["opex_prev"] - before["opex_prev"] == pytest.approx(5.00)
    assert after["buffer_opex"] - before["buffer_opex"] == pytest.approx(10.00)
    assert after["total"] - before["total"] == pytest.approx(115.00)
