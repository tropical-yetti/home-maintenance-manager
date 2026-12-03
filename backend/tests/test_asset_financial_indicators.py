from datetime import date

from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _make_asset(**overrides):
    payload = {"name": "Test asset", **overrides}
    return client.post("/api/assets", json=payload).json()


def _make_work_order(asset_id, **overrides):
    payload = {
        "asset_id": asset_id,
        "work_type": "corrective",
        "performed_at": date.today().isoformat(),
        "description": "Test work order",
        **overrides,
    }
    return client.post("/api/work-orders", json=payload).json()


def _get_asset(asset_id):
    return client.get(f"/api/assets/{asset_id}").json()


def test_monthly_capex_provision_amortizes_replacement_value_minus_residual():
    asset = _make_asset(replacement_value="1200.00", residual_value="200.00", useful_life_months=20)

    assert _get_asset(asset["id"])["monthly_capex_provision"] == "50.00"


def test_monthly_capex_provision_falls_back_to_purchase_value_when_replacement_unset():
    asset = _make_asset(purchase_value="600.00", useful_life_months=12)

    assert _get_asset(asset["id"])["monthly_capex_provision"] == "50.00"


def test_monthly_capex_provision_is_none_without_useful_life_months():
    asset = _make_asset(purchase_value="600.00")

    assert _get_asset(asset["id"])["monthly_capex_provision"] is None


def test_tco_is_purchase_value_plus_work_order_costs():
    asset = _make_asset(purchase_value="1000.00")
    _make_work_order(asset["id"], cost="150.00")
    _make_work_order(asset["id"], cost="50.00", work_type="preventive")

    assert _get_asset(asset["id"])["tco"] == "1200.00"


def test_tco_is_none_without_purchase_value():
    asset = _make_asset()
    _make_work_order(asset["id"], cost="150.00")

    assert _get_asset(asset["id"])["tco"] is None


def test_pct_life_used_based_on_months_since_purchase():
    purchase_date = (date.today() - relativedelta(months=12)).isoformat()
    asset = _make_asset(purchase_date=purchase_date, useful_life_months=24)

    assert float(_get_asset(asset["id"])["pct_life_used"]) == 50.0


def test_pct_life_used_can_exceed_100_past_useful_life():
    purchase_date = (date.today() - relativedelta(months=30)).isoformat()
    asset = _make_asset(purchase_date=purchase_date, useful_life_months=24)

    assert float(_get_asset(asset["id"])["pct_life_used"]) == 125.0


def test_pct_life_used_is_none_without_purchase_date_or_useful_life():
    asset = _make_asset(useful_life_months=24)
    assert _get_asset(asset["id"])["pct_life_used"] is None

    asset = _make_asset(purchase_date=date.today().isoformat())
    assert _get_asset(asset["id"])["pct_life_used"] is None


def test_fatigue_index_is_recent_corrective_costs_over_base_value():
    asset = _make_asset(replacement_value="1000.00")
    _make_work_order(asset["id"], work_type="corrective", cost="300.00")

    assert float(_get_asset(asset["id"])["fatigue_index"]) == 0.30


def test_fatigue_index_excludes_preventive_work_orders():
    asset = _make_asset(replacement_value="1000.00")
    _make_work_order(asset["id"], work_type="preventive", cost="500.00")

    assert float(_get_asset(asset["id"])["fatigue_index"]) == 0.0


def test_fatigue_index_excludes_corrective_work_orders_older_than_12_months():
    asset = _make_asset(replacement_value="1000.00")
    old_date = (date.today() - relativedelta(months=13)).isoformat()
    _make_work_order(asset["id"], work_type="corrective", cost="500.00", performed_at=old_date)

    assert float(_get_asset(asset["id"])["fatigue_index"]) == 0.0


def test_fatigue_index_is_none_without_a_base_value():
    asset = _make_asset()
    _make_work_order(asset["id"], work_type="corrective", cost="500.00")

    assert _get_asset(asset["id"])["fatigue_index"] is None


def test_replacement_alert_warning_requires_both_half_life_and_moderate_fatigue():
    purchase_date = (date.today() - relativedelta(months=12)).isoformat()
    asset = _make_asset(replacement_value="1000.00", useful_life_months=24, purchase_date=purchase_date)
    _make_work_order(asset["id"], work_type="corrective", cost="400.00")  # fatigue 0.40

    assert _get_asset(asset["id"])["replacement_alert"] == "warning"


def test_replacement_alert_critical_when_fatigue_is_high_even_on_a_new_asset():
    asset = _make_asset(replacement_value="1000.00", useful_life_months=24, purchase_date=date.today().isoformat())
    _make_work_order(asset["id"], work_type="corrective", cost="600.00")  # fatigue 0.60, life ~0%

    assert _get_asset(asset["id"])["replacement_alert"] == "critical"


def test_replacement_alert_is_none_when_neither_threshold_is_met():
    purchase_date = (date.today() - relativedelta(months=12)).isoformat()
    asset = _make_asset(replacement_value="1000.00", useful_life_months=24, purchase_date=purchase_date)
    _make_work_order(asset["id"], work_type="corrective", cost="200.00")  # fatigue 0.20, life 50%

    assert _get_asset(asset["id"])["replacement_alert"] is None
