from datetime import date

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _make_asset_and_plan(asset_name="Dishwasher", plan_name="Seal replacement"):
    asset = client.post("/api/assets", json={"name": asset_name}).json()
    plan = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": plan_name,
            "description": None,
            "interval_months": 12,
        },
    ).json()
    return asset, plan


def test_create_work_order_preventive_resets_plan_cycle():
    asset, plan = _make_asset_and_plan()
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": "2020-01-01",
            "description": "First run",
        },
    )
    overdue = client.get("/api/forecast").json()
    entry_before = next(f for f in overdue if f["id"] == plan["id"])
    assert entry_before["status"] == "overdue"

    today = date.today().isoformat()
    response = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "corrective",
            "performed_at": today,
            "description": "Pump failed early, replaced ahead of schedule",
        },
    )
    assert response.status_code == 201

    forecast = client.get("/api/forecast").json()
    entry_after = next(f for f in forecast if f["id"] == plan["id"])
    assert entry_after["last_performed_at"] == today
    assert entry_after["status"] not in ("overdue", "due_soon")


def test_work_order_meter_at_execution_advances_plan_and_asset_meter():
    asset, plan = _make_asset_and_plan("Car", "Oil change")
    client.put(
        f"/api/assets/{asset['id']}",
        json={"name": "Car", "category": "appliance", "current_meter": 10000, "meter_unit": "km"},
    )

    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": "2026-01-01",
            "description": "Oil changed",
            "meter_at_execution": 10500,
        },
    )

    assert client.get(f"/api/assets/{asset['id']}").json()["current_meter"] == 10500
    plan_reloaded = client.get("/api/forecast").json()
    entry = next(f for f in plan_reloaded if f["id"] == plan["id"])
    assert entry["last_performed_meter"] == 10500


def test_work_order_meter_at_execution_never_decreases_asset_meter():
    asset = client.post(
        "/api/assets",
        json={"name": "Car", "current_meter": 10000, "meter_unit": "km"},
    ).json()

    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Backdated entry with a lower reading",
            "meter_at_execution": 9000,
        },
    )

    assert client.get(f"/api/assets/{asset['id']}").json()["current_meter"] == 10000


def test_work_order_upgrade_extends_asset_useful_life_months():
    asset = client.post(
        "/api/assets", json={"name": "Water heater", "useful_life_months": 120}
    ).json()

    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "upgrade",
            "performed_at": "2026-01-01",
            "description": "New anode rod",
            "extends_life_months": 24,
        },
    ).json()

    assert client.get(f"/api/assets/{asset['id']}").json()["useful_life_months"] == 144

    client.delete(f"/api/work-orders/{work_order['id']}")
    assert client.get(f"/api/assets/{asset['id']}").json()["useful_life_months"] == 120


def test_work_order_extends_life_months_ignored_for_non_upgrade_work_type():
    asset = client.post(
        "/api/assets", json={"name": "Water heater", "useful_life_months": 120}
    ).json()

    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Replaced a valve",
            "extends_life_months": 24,
        },
    )

    assert client.get(f"/api/assets/{asset['id']}").json()["useful_life_months"] == 120


def test_updating_work_order_life_extension_reverses_old_and_applies_new():
    asset = client.post(
        "/api/assets", json={"name": "Water heater", "useful_life_months": 120}
    ).json()

    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "upgrade",
            "performed_at": "2026-01-01",
            "description": "New anode rod",
            "extends_life_months": 24,
        },
    ).json()
    assert client.get(f"/api/assets/{asset['id']}").json()["useful_life_months"] == 144

    client.put(
        f"/api/work-orders/{work_order['id']}",
        json={
            "asset_id": asset["id"],
            "work_type": "upgrade",
            "performed_at": "2026-01-01",
            "description": "New anode rod, corrected estimate",
            "extends_life_months": 36,
        },
    )

    assert client.get(f"/api/assets/{asset['id']}").json()["useful_life_months"] == 156


def test_work_order_without_plan_is_allowed():
    asset = client.post("/api/assets", json={"name": "Car"}).json()
    response = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "upgrade",
            "performed_at": "2026-01-01",
            "description": "Installed a dash cam",
            "cost": "250.00",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["maintenance_plan_id"] is None
    assert body["cost"] == "250.00"


def test_work_order_defaults_cost_to_zero():
    asset = client.post("/api/assets", json={"name": "Car"}).json()
    response = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Flat tire",
        },
    ).json()
    assert response["cost"] == "0.00"


def test_work_order_rejects_plan_belonging_to_a_different_asset():
    asset_a, plan_a = _make_asset_and_plan("Asset A", "Plan A")
    asset_b, _ = _make_asset_and_plan("Asset B", "Plan B")

    response = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset_b["id"],
            "maintenance_plan_id": plan_a["id"],
            "work_type": "preventive",
            "performed_at": "2026-01-01",
            "description": "Mismatched plan",
        },
    )
    assert response.status_code == 400


def test_work_order_validates_missing_references():
    asset, plan = _make_asset_and_plan()
    supply = client.post("/api/supplies", json={"name": "Gasket", "sku": None}).json()

    missing_asset = client.post(
        "/api/work-orders",
        json={"asset_id": 999, "work_type": "corrective", "performed_at": "2026-01-01", "description": "x"},
    )
    assert missing_asset.status_code == 404

    missing_plan = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": 999,
            "work_type": "preventive",
            "performed_at": "2026-01-01",
            "description": "x",
        },
    )
    assert missing_plan.status_code == 404

    missing_provider = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "provider_id": 999,
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "x",
        },
    )
    assert missing_provider.status_code == 404

    missing_supply = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "x",
            "supply_usages": [{"supply_id": 999, "quantity_used": 1}],
        },
    )
    assert missing_supply.status_code == 404
    assert supply  # created only to prove the valid-reference path is reachable too


def test_work_order_supply_usage_consumes_and_returns_stock_on_delete():
    asset, plan = _make_asset_and_plan()
    supply = client.post(
        "/api/supplies", json={"name": "Gasket", "sku": None, "quantity_in_stock": 5}
    ).json()

    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": "2026-01-01",
            "description": "Replaced gasket",
            "supply_usages": [{"supply_id": supply["id"], "quantity_used": 2}],
        },
    ).json()
    assert client.get(f"/api/supplies/{supply['id']}").json()["quantity_in_stock"] == 3

    response = client.delete(f"/api/work-orders/{work_order['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/supplies/{supply['id']}").json()["quantity_in_stock"] == 5


def test_work_order_supply_usage_allows_negative_stock():
    asset = client.post("/api/assets", json={"name": "Dryer"}).json()
    supply = client.post(
        "/api/supplies", json={"name": "Belt", "sku": None, "quantity_in_stock": 0}
    ).json()

    response = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Belt snapped, bought one specifically for this",
            "supply_usages": [{"supply_id": supply["id"], "quantity_used": 1}],
        },
    )
    assert response.status_code == 201
    assert client.get(f"/api/supplies/{supply['id']}").json()["quantity_in_stock"] == -1


def test_work_order_supply_usage_does_not_touch_untracked_stock():
    asset = client.post("/api/assets", json={"name": "Dryer"}).json()
    supply = client.post("/api/supplies", json={"name": "Belt", "sku": None}).json()
    assert supply["quantity_in_stock"] is None

    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Belt snapped",
            "supply_usages": [{"supply_id": supply["id"], "quantity_used": 1}],
        },
    )

    assert client.get(f"/api/supplies/{supply['id']}").json()["quantity_in_stock"] is None


def test_updating_work_order_supply_usage_reverses_old_and_applies_new():
    asset = client.post("/api/assets", json={"name": "Dryer"}).json()
    belt = client.post(
        "/api/supplies", json={"name": "Belt", "sku": None, "quantity_in_stock": 5}
    ).json()
    pulley = client.post(
        "/api/supplies", json={"name": "Pulley", "sku": None, "quantity_in_stock": 5}
    ).json()

    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Belt snapped",
            "supply_usages": [{"supply_id": belt["id"], "quantity_used": 2}],
        },
    ).json()
    assert client.get(f"/api/supplies/{belt['id']}").json()["quantity_in_stock"] == 3

    updated = client.put(
        f"/api/work-orders/{work_order['id']}",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Actually it was the pulley too",
            "supply_usages": [{"supply_id": pulley["id"], "quantity_used": 1}],
        },
    )
    assert updated.status_code == 200

    assert client.get(f"/api/supplies/{belt['id']}").json()["quantity_in_stock"] == 5
    assert client.get(f"/api/supplies/{pulley['id']}").json()["quantity_in_stock"] == 4


def test_deleting_maintenance_plan_detaches_work_order_reference():
    asset, plan = _make_asset_and_plan()
    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": "2026-08-10",
            "description": "Seal failed early",
        },
    ).json()

    response = client.delete(f"/api/maintenance-plans/{plan['id']}")

    assert response.status_code == 204
    reloaded = client.get(f"/api/work-orders/{work_order['id']}").json()
    assert reloaded["maintenance_plan_id"] is None


def test_deleting_asset_cascades_work_orders():
    asset, plan = _make_asset_and_plan()
    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": "2026-08-10",
            "description": "Seal replaced",
        },
    ).json()

    response = client.delete(f"/api/assets/{asset['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/work-orders/{work_order['id']}").status_code == 404


def test_list_work_orders_filters_by_asset_and_plan():
    asset_a, plan_a = _make_asset_and_plan("Asset A", "Plan A")
    asset_b, _ = _make_asset_and_plan("Asset B", "Plan B")
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset_a["id"],
            "maintenance_plan_id": plan_a["id"],
            "work_type": "preventive",
            "performed_at": "2026-01-01",
            "description": "On asset A, plan A",
        },
    )
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset_b["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-02",
            "description": "On asset B, no plan",
        },
    )

    by_asset = client.get("/api/work-orders", params={"asset_id": asset_a["id"]}).json()
    assert all(w["asset_id"] == asset_a["id"] for w in by_asset)
    assert len(by_asset) == 1

    by_plan = client.get("/api/work-orders", params={"maintenance_plan_id": plan_a["id"]}).json()
    assert all(w["maintenance_plan_id"] == plan_a["id"] for w in by_plan)
    assert len(by_plan) == 1
