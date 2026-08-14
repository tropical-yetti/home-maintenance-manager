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
