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
    assert body["useful_life_years"] is None


def test_asset_financial_fields_round_trip():
    response = client.post(
        "/api/assets",
        json={
            "name": "Refrigerator",
            "brand": "Brastemp",
            "purchase_value": "3499.90",
            "purchase_date": "2024-03-15",
            "useful_life_years": 10,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["purchase_value"] == "3499.90"
    assert body["purchase_date"] == "2024-03-15"
    assert body["useful_life_years"] == 10

    updated = client.put(
        f"/api/assets/{body['id']}",
        json={
            "name": "Refrigerator",
            "brand": "Brastemp",
            "purchase_value": "3599.00",
            "purchase_date": "2024-03-15",
            "useful_life_years": 12,
        },
    ).json()
    assert updated["purchase_value"] == "3599.00"
    assert updated["useful_life_years"] == 12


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

    updated = client.post(
        f"/api/maintenance-plans/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    ).json()
    assert updated["last_performed_at"] == "2026-01-01"

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == item["id"])
    assert entry["next_due_at"] == "2026-07-01"
    assert entry["status"] == "overdue"


def test_maintenance_plan_stock_quantity():
    asset = client.post("/api/assets", json={"name": "Water filter system"}).json()

    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 3,
        },
    ).json()
    assert item["quantity_in_stock"] == 3

    updated = client.put(
        f"/api/maintenance-plans/{item['id']}",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()
    assert updated["quantity_in_stock"] == 2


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


def test_log_completion_decrements_stock():
    asset = client.post("/api/assets", json={"name": "Water filter system"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 3,
        },
    ).json()

    updated = client.post(
        f"/api/maintenance-plans/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    ).json()

    assert updated["quantity_in_stock"] == 2


def test_log_completion_does_not_touch_untracked_stock():
    asset = client.post("/api/assets", json={"name": "Rug"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Washing",
            "description": None,
            "interval_months": 6,
        },
    ).json()
    assert item["quantity_in_stock"] is None

    updated = client.post(
        f"/api/maintenance-plans/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    ).json()

    assert updated["quantity_in_stock"] is None


def test_log_completion_allows_stock_to_go_negative():
    asset = client.post("/api/assets", json={"name": "Dryer"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BELT-01",
            "name": "Belt replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 0,
        },
    ).json()

    response = client.post(
        f"/api/maintenance-plans/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    )

    assert response.status_code == 200
    assert response.json()["quantity_in_stock"] == -1


def test_forecast_due_soon_window_is_15_days():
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
            f"/api/maintenance-plans/{item['id']}/log-completion",
            json={"performed_at": performed_at.isoformat()},
        )
        return item["id"]

    within_window_id = make_item("Anode inspection", 10)
    outside_window_id = make_item("Pressure valve check", 20)

    forecast = client.get("/api/forecast").json()
    within_window = next(f for f in forecast if f["id"] == within_window_id)
    outside_window = next(f for f in forecast if f["id"] == outside_window_id)

    assert within_window["status"] == "due_soon"
    assert outside_window["status"] == "ok"


def test_extraordinary_maintenance_with_replaced_item():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()

    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )
    assert entry.status_code == 201
    assert entry.json()["replaced_maintenance_item_id"] == item["id"]


def test_extraordinary_maintenance_resets_replaced_item_cycle():
    asset = client.post("/api/assets", json={"name": "Dishwasher"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "PUMP-01",
            "name": "Drain pump replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()

    client.post(
        f"/api/maintenance-plans/{item['id']}/log-completion",
        json={"performed_at": "2020-01-01"},
    )
    forecast = client.get("/api/forecast").json()
    entry_before = next(f for f in forecast if f["id"] == item["id"])
    assert entry_before["status"] == "overdue"

    today = date.today().isoformat()
    response = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": today,
            "description": "Pump failed early, replaced ahead of schedule",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )
    assert response.status_code == 201

    forecast = client.get("/api/forecast").json()
    entry_after = next(f for f in forecast if f["id"] == item["id"])
    assert entry_after["last_performed_at"] == today
    assert entry_after["status"] != "overdue"
    assert entry_after["status"] != "due_soon"


def test_extraordinary_maintenance_consumes_stock():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()

    client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )

    updated_item = client.get(f"/api/maintenance-plans/{item['id']}").json()
    assert updated_item["quantity_in_stock"] == 1


def test_extraordinary_maintenance_allows_stock_to_go_negative():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 0,
        },
    ).json()

    response = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped, bought a replacement specifically for this",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )

    assert response.status_code == 201
    updated_item = client.get(f"/api/maintenance-plans/{item['id']}").json()
    assert updated_item["quantity_in_stock"] == -1


def test_editing_extraordinary_maintenance_without_changing_replaced_item_does_not_double_consume():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()

    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-plans/{item['id']}").json()["quantity_in_stock"] == 1

    client.put(
        f"/api/extraordinary-maintenances/{entry['id']}",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped (typo fixed)",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )

    assert client.get(f"/api/maintenance-plans/{item['id']}").json()["quantity_in_stock"] == 1


def test_changing_replaced_item_on_update_returns_old_stock_and_consumes_new():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item_a = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()
    item_b = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 6,
            "quantity_in_stock": 2,
        },
    ).json()

    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item_a["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-plans/{item_a['id']}").json()["quantity_in_stock"] == 1

    client.put(
        f"/api/extraordinary-maintenances/{entry['id']}",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Actually it was the filter that failed",
            "replaced_maintenance_item_id": item_b["id"],
            "notes": None,
        },
    )

    assert client.get(f"/api/maintenance-plans/{item_a['id']}").json()["quantity_in_stock"] == 2
    assert client.get(f"/api/maintenance-plans/{item_b['id']}").json()["quantity_in_stock"] == 1


def test_clearing_replaced_item_on_update_returns_stock():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()

    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-plans/{item['id']}").json()["quantity_in_stock"] == 1

    client.put(
        f"/api/extraordinary-maintenances/{entry['id']}",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Turned out unrelated to the brush",
            "replaced_maintenance_item_id": None,
            "notes": None,
        },
    )

    assert client.get(f"/api/maintenance-plans/{item['id']}").json()["quantity_in_stock"] == 2


def test_deleting_extraordinary_maintenance_returns_stock():
    asset = client.post("/api/assets", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()

    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-plans/{item['id']}").json()["quantity_in_stock"] == 1

    response = client.delete(f"/api/extraordinary-maintenances/{entry['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/maintenance-plans/{item['id']}").json()["quantity_in_stock"] == 2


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


def test_deleting_maintenance_plan_detaches_extraordinary_maintenance_reference():
    asset = client.post("/api/assets", json={"name": "Dishwasher"}).json()
    item = client.post(
        "/api/maintenance-plans",
        json={
            "asset_id": asset["id"],
            "sku": None,
            "name": "Seal replacement",
            "description": None,
            "interval_months": 18,
        },
    ).json()
    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "asset_id": asset["id"],
            "performed_at": "2026-08-10",
            "description": "Seal failed early",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()

    response = client.delete(f"/api/maintenance-plans/{item['id']}")

    assert response.status_code == 204
    reloaded = client.get("/api/extraordinary-maintenances").json()
    reloaded_entry = next(e for e in reloaded if e["id"] == entry["id"])
    assert reloaded_entry["replaced_maintenance_item_id"] is None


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
