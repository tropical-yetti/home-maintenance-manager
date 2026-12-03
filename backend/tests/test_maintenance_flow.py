from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_asset_without_brand_model():
    response = client.post("/api/assets", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["brand"] is None
    assert body["model"] is None


def test_asset_without_financial_fields_defaults_to_none():
    response = client.post("/api/assets", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["purchase_value"] is None
    assert body["purchase_date"] is None
    assert body["useful_life_months"] is None


def test_asset_financial_fields_round_trip():
    response = client.post(
        "/api/assets",
        json={
            "name": "Refrigerator",
            "brand": "Brastemp",
            "purchase_value": "3499.90",
            "purchase_date": "2024-03-15",
            "useful_life_months": 120,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["purchase_value"] == "3499.90"
    assert body["purchase_date"] == "2024-03-15"
    assert body["useful_life_months"] == 120

    updated = client.put(
        f"/api/assets/{body['id']}",
        json={
            "name": "Refrigerator",
            "brand": "Brastemp",
            "purchase_value": "3599.00",
            "purchase_date": "2024-03-15",
            "useful_life_months": 144,
        },
    ).json()
    assert updated["purchase_value"] == "3599.00"
    assert updated["useful_life_months"] == 144


def test_asset_meter_fields_round_trip():
    response = client.post(
        "/api/assets",
        json={"name": "Car", "category": "vehicle", "current_meter": 15000, "meter_unit": "km"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["current_meter"] == 15000
    assert body["meter_unit"] == "km"

    updated = client.put(
        f"/api/assets/{body['id']}",
        json={"name": "Car", "category": "vehicle", "current_meter": 15200, "meter_unit": "km"},
    ).json()
    assert updated["current_meter"] == 15200


def test_asset_residual_value_defaults_to_zero_and_capex_fields_are_optional():
    response = client.post("/api/assets", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["residual_value"] == "0.00"
    assert body["warranty_expiry_date"] is None
    assert body["replacement_value"] is None


def test_asset_capex_fields_round_trip():
    response = client.post(
        "/api/assets",
        json={
            "name": "Water heater",
            "warranty_expiry_date": "2027-06-01",
            "replacement_value": "1200.00",
            "residual_value": "50.00",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["warranty_expiry_date"] == "2027-06-01"
    assert body["replacement_value"] == "1200.00"
    assert body["residual_value"] == "50.00"

    updated = client.put(
        f"/api/assets/{body['id']}",
        json={
            "name": "Water heater",
            "warranty_expiry_date": "2027-06-01",
            "replacement_value": "1350.00",
            "residual_value": "50.00",
        },
    ).json()
    assert updated["replacement_value"] == "1350.00"


def test_asset_category_and_status_default():
    response = client.post("/api/assets", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "appliance"
    assert body["status"] == "active"
    assert body["parent_id"] is None
    assert body["location_id"] is None


def test_asset_category_and_status_round_trip():
    response = client.post(
        "/api/assets", json={"name": "Family car", "category": "vehicle", "status": "in_maintenance"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "vehicle"
    assert body["status"] == "in_maintenance"

    updated = client.put(
        f"/api/assets/{body['id']}",
        json={"name": "Family car", "category": "vehicle", "status": "retired"},
    ).json()
    assert updated["status"] == "retired"


def test_asset_location_id_round_trip_and_missing_location_rejected():
    location = client.post("/api/locations", json={"name": "Garage"}).json()

    response = client.post(
        "/api/assets", json={"name": "Lawnmower", "location_id": location["id"]}
    )
    assert response.status_code == 201
    assert response.json()["location_id"] == location["id"]

    missing = client.post("/api/assets", json={"name": "Lawnmower", "location_id": 999999})
    assert missing.status_code == 404


def test_asset_parent_id_round_trip_rejects_self_and_missing_parent():
    car = client.post("/api/assets", json={"name": "Car", "category": "vehicle"}).json()

    tires = client.post(
        "/api/assets", json={"name": "Tire set", "category": "other", "parent_id": car["id"]}
    )
    assert tires.status_code == 201
    assert tires.json()["parent_id"] == car["id"]

    self_parent = client.put(
        f"/api/assets/{car['id']}",
        json={"name": "Car", "category": "vehicle", "parent_id": car["id"]},
    )
    assert self_parent.status_code == 400

    missing_parent = client.post(
        "/api/assets", json={"name": "Orphan", "parent_id": 999999}
    )
    assert missing_parent.status_code == 404


def test_deleting_parent_asset_detaches_children():
    car = client.post("/api/assets", json={"name": "Car", "category": "vehicle"}).json()
    tires = client.post(
        "/api/assets", json={"name": "Tire set", "parent_id": car["id"]}
    ).json()

    client.delete(f"/api/assets/{car['id']}")

    refreshed = client.get(f"/api/assets/{tires['id']}").json()
    assert refreshed["parent_id"] is None


def test_maintenance_plan_forecast_and_completion():
    asset = client.post(
        "/api/assets",
        json={"name": "Vacuum cleaner", "brand": "WAP", "model": "Power Speed 2000"},
    ).json()

    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Cleaning",
            "description": None,
            "interval_months": 6,
        },
    ).json()
    assert item["last_performed_at"] is None

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == item["id"])
    assert entry["status"] == "unscheduled"
    assert entry["next_due_at"] is None

    work_order = client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": item["id"],
            "work_type": "preventive",
            "performed_at": "2026-01-01",
            "description": "Cleaning performed",
        },
    )
    assert work_order.status_code == 201

    updated = client.get(f"/api/maintenance-plans/{item['id']}").json()
    assert updated["last_performed_at"] == "2026-01-01"

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == item["id"])
    assert entry["next_due_at"] == "2026-07-01"
    assert entry["status"] == "overdue"


def test_maintenance_plan_estimated_cost_defaults_to_none_and_rounds_trips():
    asset = client.post("/api/assets", json={"name": "Water filter system"}).json()

    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()
    assert item["estimated_cost"] is None

    created = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-02",
            "name": "Membrane replacement",
            "description": None,
            "interval_months": 24,
            "estimated_cost": "89.90",
        },
    ).json()
    assert created["estimated_cost"] == "89.90"

    updated = client.put(
        f"/api/maintenance-plans/{created['id']}",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-02",
            "name": "Membrane replacement",
            "description": None,
            "interval_months": 24,
            "estimated_cost": "99.90",
        },
    ).json()
    assert updated["estimated_cost"] == "99.90"


def test_maintenance_plan_requires_at_least_one_interval():
    asset = client.post("/api/assets", json={"name": "Car", "category": "vehicle"}).json()

    response = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Oil change",
            "description": None,
        },
    )
    assert response.status_code == 422


def test_maintenance_plan_meter_only_interval_is_allowed():
    asset = client.post("/api/assets", json={"name": "Car", "category": "vehicle"}).json()

    response = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Oil change",
            "description": None,
            "interval_meter": 10000,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["interval_months"] is None
    assert body["interval_meter"] == 10000


def test_forecast_due_soon_window_is_30_days():
    asset = client.post("/api/assets", json={"name": "Water heater"}).json()

    def make_item(name, days_until_due):
        item = client.post(
            "/api/maintenance-plans",
            json={
                "asset_id": asset["id"],
                "sku": None,
                "name": name,
                "description": None,
                "interval_months": 1,
            },
        ).json()
        performed_at = date.today() + timedelta(days=days_until_due) - relativedelta(months=1)
        client.post(
            "/api/work-orders",
            json={
                "asset_id": asset["id"],
                "maintenance_plan_id": item["id"],
                "work_type": "preventive",
                "performed_at": performed_at.isoformat(),
                "description": name,
            },
        )
        return item["id"]

    within_window_id = make_item("Anode inspection", 25)
    outside_window_id = make_item("Pressure valve check", 40)

    forecast = client.get("/api/forecast").json()
    within_window = next(f for f in forecast if f["id"] == within_window_id)
    outside_window = next(f for f in forecast if f["id"] == outside_window_id)

    assert within_window["status"] == "due_soon"
    assert outside_window["status"] == "ok"


def _make_meter_plan(asset_id, interval_meter=10000):
    return client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset_id,
            "sku": None,
            "name": "Oil change",
            "description": None,
            "interval_meter": interval_meter,
        },
    ).json()


def test_forecast_meter_only_plan_is_unscheduled_until_first_work_order():
    asset = client.post("/api/assets", json={"name": "Car", "category": "vehicle"}).json()
    plan = _make_meter_plan(asset["id"])

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == plan["id"])
    assert entry["status"] == "unscheduled"
    assert entry["next_due_meter"] is None


def test_forecast_meter_based_overdue_even_when_time_criterion_is_ok():
    asset = client.post(
        "/api/assets", json={"name": "Car", "category": "vehicle", "current_meter": 21000}
    ).json()
    plan = _make_meter_plan(asset["id"], interval_meter=10000)
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": date.today().isoformat(),
            "description": "Oil changed",
            "meter_at_execution": 10000,
        },
    )

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == plan["id"])
    assert entry["next_due_meter"] == 20000
    assert entry["status"] == "overdue"


def test_forecast_meter_based_due_soon_within_10_percent_of_interval():
    asset = client.post(
        "/api/assets", json={"name": "Car", "category": "vehicle", "current_meter": 19500}
    ).json()
    plan = _make_meter_plan(asset["id"], interval_meter=10000)
    client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "maintenance_plan_id": plan["id"],
            "work_type": "preventive",
            "performed_at": date.today().isoformat(),
            "description": "Oil changed",
            "meter_at_execution": 10000,
        },
    )

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == plan["id"])
    assert entry["next_due_meter"] == 20000
    assert entry["status"] == "due_soon"


def test_forecast_excludes_plans_for_non_active_assets():
    asset = client.post("/api/assets", json={"name": "Old fridge"}).json()
    plan = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Filter cleaning",
            "description": None,
            "interval_months": 6,
        },
    ).json()
    client.put(
        f"/api/assets/{asset['id']}",
        json={"name": "Old fridge", "category": "appliance", "status": "retired"},
    )

    forecast = client.get("/api/forecast").json()
    assert all(f["id"] != plan["id"] for f in forecast)


def test_forecast_flags_missing_supplies_below_default_quantity():
    asset = client.post("/api/assets", json={"name": "Fridge"}).json()
    plan = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Gasket replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()
    low_stock_supply = client.post(
        "/api/supplies", json={"name": "Gasket", "sku": None, "quantity_in_stock": 1}
    ).json()
    ok_stock_supply = client.post(
        "/api/supplies", json={"name": "Screws", "sku": None, "quantity_in_stock": 10}
    ).json()
    untracked_supply = client.post(
        "/api/supplies", json={"name": "Lubricant", "sku": None}
    ).json()
    client.post(
        "/api/maintenance-plan-supplies",
        json={
            "maintenance_plan_id": plan["id"],
            "supply_id": low_stock_supply["id"],
            "default_quantity": 2,
        },
    )
    client.post(
        "/api/maintenance-plan-supplies",
        json={
            "maintenance_plan_id": plan["id"],
            "supply_id": ok_stock_supply["id"],
            "default_quantity": 2,
        },
    )
    client.post(
        "/api/maintenance-plan-supplies",
        json={
            "maintenance_plan_id": plan["id"],
            "supply_id": untracked_supply["id"],
            "default_quantity": 1,
        },
    )

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == plan["id"])

    assert len(entry["missing_supplies"]) == 1
    assert entry["missing_supplies"][0]["supply_id"] == low_stock_supply["id"]
    assert entry["missing_supplies"][0]["quantity_in_stock"] == 1
    assert entry["missing_supplies"][0]["default_quantity"] == 2


def test_sqlite_foreign_keys_pragma_is_enabled():
    from app.database import engine

    with engine.connect() as conn:
        result = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
    assert result == 1


def test_deleting_maintenance_plan_cascades_to_plan_supply_link():
    asset = client.post("/api/assets", json={"name": "Water heater"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Anode rod replacement",
            "description": None,
            "interval_months": 24,
        },
    ).json()
    supply = client.post(
        "/api/supplies",
        json={"name": "Anode rod", "sku": None, "description": None, "unit": "unit"},
    ).json()
    link = client.post(
        "/api/maintenance-plan-supplies",
        json={"maintenance_plan_id": item["id"], "supply_id": supply["id"]},
    ).json()

    response = client.delete(f"/api/maintenance-plans/{item['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/maintenance-plan-supplies/{link['id']}").status_code == 404
    # The supply itself is untouched — only the link row is gone.
    assert client.get(f"/api/supplies/{supply['id']}").status_code == 200


def test_deleting_asset_cascades_to_plan_supply_link():
    asset = client.post("/api/assets", json={"name": "Air conditioner"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Filter cleaning",
            "description": None,
            "interval_months": 3,
        },
    ).json()
    supply = client.post(
        "/api/supplies",
        json={"name": "Filter", "sku": None, "description": None, "unit": "unit"},
    ).json()
    link = client.post(
        "/api/maintenance-plan-supplies",
        json={"maintenance_plan_id": item["id"], "supply_id": supply["id"]},
    ).json()

    response = client.delete(f"/api/assets/{asset['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/maintenance-plan-supplies/{link['id']}").status_code == 404
    assert client.get(f"/api/supplies/{supply['id']}").status_code == 200
