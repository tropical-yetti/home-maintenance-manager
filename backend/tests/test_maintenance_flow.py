from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_appliance_without_brand_model():
    response = client.post("/api/appliances", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["brand"] is None
    assert body["model"] is None


def test_appliance_without_financial_fields_defaults_to_none():
    response = client.post("/api/appliances", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["purchase_value"] is None
    assert body["purchase_date"] is None
    assert body["useful_life_years"] is None


def test_appliance_financial_fields_round_trip():
    response = client.post(
        "/api/appliances",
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
        f"/api/appliances/{body['id']}",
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


def test_appliance_residual_value_defaults_to_zero_and_capex_fields_are_optional():
    response = client.post("/api/appliances", json={"name": "Rug"})
    assert response.status_code == 201
    body = response.json()
    assert body["residual_value"] == "0.00"
    assert body["warranty_expiry_date"] is None
    assert body["replacement_value"] is None


def test_appliance_capex_fields_round_trip():
    response = client.post(
        "/api/appliances",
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
        f"/api/appliances/{body['id']}",
        json={
            "name": "Water heater",
            "warranty_expiry_date": "2027-06-01",
            "replacement_value": "1350.00",
            "residual_value": "50.00",
        },
    ).json()
    assert updated["replacement_value"] == "1350.00"


def test_maintenance_item_forecast_and_completion():
    appliance = client.post(
        "/api/appliances",
        json={"name": "Vacuum cleaner", "brand": "WAP", "model": "Power Speed 2000"},
    ).json()

    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
        f"/api/maintenance-items/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    ).json()
    assert updated["last_performed_at"] == "2026-01-01"

    forecast = client.get("/api/forecast").json()
    entry = next(f for f in forecast if f["id"] == item["id"])
    assert entry["next_due_at"] == "2026-07-01"
    assert entry["status"] == "overdue"


def test_maintenance_item_stock_quantity():
    appliance = client.post("/api/appliances", json={"name": "Water filter system"}).json()

    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 3,
        },
    ).json()
    assert item["quantity_in_stock"] == 3

    updated = client.put(
        f"/api/maintenance-items/{item['id']}",
        json={
            "appliance_id": appliance["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()
    assert updated["quantity_in_stock"] == 2


def test_maintenance_item_estimated_cost_defaults_to_none_and_rounds_trips():
    appliance = client.post("/api/appliances", json={"name": "Water filter system"}).json()

    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()
    assert item["estimated_cost"] is None

    created = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "FILTER-02",
            "name": "Membrane replacement",
            "description": None,
            "interval_months": 24,
            "estimated_cost": "89.90",
        },
    ).json()
    assert created["estimated_cost"] == "89.90"

    updated = client.put(
        f"/api/maintenance-items/{created['id']}",
        json={
            "appliance_id": appliance["id"],
            "sku": "FILTER-02",
            "name": "Membrane replacement",
            "description": None,
            "interval_months": 24,
            "estimated_cost": "99.90",
        },
    ).json()
    assert updated["estimated_cost"] == "99.90"


def test_log_completion_decrements_stock():
    appliance = client.post("/api/appliances", json={"name": "Water filter system"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "FILTER-01",
            "name": "Filter replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 3,
        },
    ).json()

    updated = client.post(
        f"/api/maintenance-items/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    ).json()

    assert updated["quantity_in_stock"] == 2


def test_log_completion_does_not_touch_untracked_stock():
    appliance = client.post("/api/appliances", json={"name": "Rug"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": None,
            "name": "Washing",
            "description": None,
            "interval_months": 6,
        },
    ).json()
    assert item["quantity_in_stock"] is None

    updated = client.post(
        f"/api/maintenance-items/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    ).json()

    assert updated["quantity_in_stock"] is None


def test_log_completion_allows_stock_to_go_negative():
    appliance = client.post("/api/appliances", json={"name": "Dryer"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "BELT-01",
            "name": "Belt replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 0,
        },
    ).json()

    response = client.post(
        f"/api/maintenance-items/{item['id']}/log-completion",
        json={"performed_at": "2026-01-01"},
    )

    assert response.status_code == 200
    assert response.json()["quantity_in_stock"] == -1


def test_forecast_due_soon_window_is_15_days():
    appliance = client.post("/api/appliances", json={"name": "Water heater"}).json()

    def make_item(name, days_until_due):
        item = client.post(
            "/api/maintenance-items",
            json={
                "appliance_id": appliance["id"],
                "sku": None,
                "name": name,
                "description": None,
                "interval_months": 1,
            },
        ).json()
        performed_at = date.today() + timedelta(days=days_until_due) - relativedelta(months=1)
        client.post(
            f"/api/maintenance-items/{item['id']}/log-completion",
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
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()

    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )
    assert entry.status_code == 201
    assert entry.json()["replaced_maintenance_item_id"] == item["id"]


def test_extraordinary_maintenance_resets_replaced_item_cycle():
    appliance = client.post("/api/appliances", json={"name": "Dishwasher"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "PUMP-01",
            "name": "Drain pump replacement",
            "description": None,
            "interval_months": 12,
        },
    ).json()

    client.post(
        f"/api/maintenance-items/{item['id']}/log-completion",
        json={"performed_at": "2020-01-01"},
    )
    forecast = client.get("/api/forecast").json()
    entry_before = next(f for f in forecast if f["id"] == item["id"])
    assert entry_before["status"] == "overdue"

    today = date.today().isoformat()
    response = client.post(
        "/api/extraordinary-maintenances",
        json={
            "appliance_id": appliance["id"],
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
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )

    updated_item = client.get(f"/api/maintenance-items/{item['id']}").json()
    assert updated_item["quantity_in_stock"] == 1


def test_extraordinary_maintenance_allows_stock_to_go_negative():
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped, bought a replacement specifically for this",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )

    assert response.status_code == 201
    updated_item = client.get(f"/api/maintenance-items/{item['id']}").json()
    assert updated_item["quantity_in_stock"] == -1


def test_editing_extraordinary_maintenance_without_changing_replaced_item_does_not_double_consume():
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-items/{item['id']}").json()["quantity_in_stock"] == 1

    client.put(
        f"/api/extraordinary-maintenances/{entry['id']}",
        json={
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped (typo fixed)",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    )

    assert client.get(f"/api/maintenance-items/{item['id']}").json()["quantity_in_stock"] == 1


def test_changing_replaced_item_on_update_returns_old_stock_and_consumes_new():
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item_a = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": "BRUSH-01",
            "name": "Brush replacement",
            "description": None,
            "interval_months": 12,
            "quantity_in_stock": 2,
        },
    ).json()
    item_b = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item_a["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-items/{item_a['id']}").json()["quantity_in_stock"] == 1

    client.put(
        f"/api/extraordinary-maintenances/{entry['id']}",
        json={
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Actually it was the filter that failed",
            "replaced_maintenance_item_id": item_b["id"],
            "notes": None,
        },
    )

    assert client.get(f"/api/maintenance-items/{item_a['id']}").json()["quantity_in_stock"] == 2
    assert client.get(f"/api/maintenance-items/{item_b['id']}").json()["quantity_in_stock"] == 1


def test_clearing_replaced_item_on_update_returns_stock():
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-items/{item['id']}").json()["quantity_in_stock"] == 1

    client.put(
        f"/api/extraordinary-maintenances/{entry['id']}",
        json={
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Turned out unrelated to the brush",
            "replaced_maintenance_item_id": None,
            "notes": None,
        },
    )

    assert client.get(f"/api/maintenance-items/{item['id']}").json()["quantity_in_stock"] == 2


def test_deleting_extraordinary_maintenance_returns_stock():
    appliance = client.post("/api/appliances", json={"name": "Robot vacuum"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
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
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Brush belt snapped",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()
    assert client.get(f"/api/maintenance-items/{item['id']}").json()["quantity_in_stock"] == 1

    response = client.delete(f"/api/extraordinary-maintenances/{entry['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/maintenance-items/{item['id']}").json()["quantity_in_stock"] == 2


def test_sqlite_foreign_keys_pragma_is_enabled():
    from app.database import engine

    with engine.connect() as conn:
        result = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
    assert result == 1


def test_deleting_maintenance_item_detaches_linked_supply_instead_of_erroring():
    appliance = client.post("/api/appliances", json={"name": "Water heater"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": None,
            "name": "Anode rod replacement",
            "description": None,
            "interval_months": 24,
        },
    ).json()
    supply = client.post(
        "/api/supplies",
        json={
            "name": "Anode rod",
            "sku": None,
            "description": None,
            "unit": "unit",
            "quantity_in_stock": 3,
            "maintenance_item_id": item["id"],
        },
    ).json()

    response = client.delete(f"/api/maintenance-items/{item['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/supplies/{supply['id']}").json()["maintenance_item_id"] is None


def test_deleting_maintenance_item_detaches_extraordinary_maintenance_reference():
    appliance = client.post("/api/appliances", json={"name": "Dishwasher"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": None,
            "name": "Seal replacement",
            "description": None,
            "interval_months": 18,
        },
    ).json()
    entry = client.post(
        "/api/extraordinary-maintenances",
        json={
            "appliance_id": appliance["id"],
            "performed_at": "2026-08-10",
            "description": "Seal failed early",
            "replaced_maintenance_item_id": item["id"],
            "notes": None,
        },
    ).json()

    response = client.delete(f"/api/maintenance-items/{item['id']}")

    assert response.status_code == 204
    reloaded = client.get("/api/extraordinary-maintenances").json()
    reloaded_entry = next(e for e in reloaded if e["id"] == entry["id"])
    assert reloaded_entry["replaced_maintenance_item_id"] is None


def test_deleting_appliance_detaches_linked_supply_instead_of_erroring():
    appliance = client.post("/api/appliances", json={"name": "Air conditioner"}).json()
    item = client.post(
        "/api/maintenance-items",
        json={
            "appliance_id": appliance["id"],
            "sku": None,
            "name": "Filter cleaning",
            "description": None,
            "interval_months": 3,
        },
    ).json()
    supply = client.post(
        "/api/supplies",
        json={
            "name": "Filter",
            "sku": None,
            "description": None,
            "unit": "unit",
            "quantity_in_stock": 2,
            "maintenance_item_id": item["id"],
        },
    ).json()

    response = client.delete(f"/api/appliances/{appliance['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/supplies/{supply['id']}").json()["maintenance_item_id"] is None
