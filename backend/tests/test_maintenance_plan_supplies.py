from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _make_asset_and_plan():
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
    return asset, plan


def test_supply_unit_cost_defaults_to_none_and_round_trips():
    created = client.post(
        "/api/supplies", json={"name": "Gasket", "sku": None, "description": None}
    ).json()
    assert created["unit_cost"] is None

    updated = client.put(
        f"/api/supplies/{created['id']}",
        json={"name": "Gasket", "sku": None, "description": None, "unit_cost": "12.50"},
    ).json()
    assert updated["unit_cost"] == "12.50"


def test_create_list_update_delete_maintenance_plan_supply():
    _, plan = _make_asset_and_plan()
    supply = client.post("/api/supplies", json={"name": "Gasket", "sku": None}).json()

    created = client.post(
        "/api/maintenance-plan-supplies",
        json={"maintenance_plan_id": plan["id"], "supply_id": supply["id"], "default_quantity": 2},
    )
    assert created.status_code == 201
    link = created.json()
    assert link["default_quantity"] == 2

    listing = client.get(
        "/api/maintenance-plan-supplies", params={"maintenance_plan_id": plan["id"]}
    ).json()
    assert [row["id"] for row in listing] == [link["id"]]

    updated = client.put(
        f"/api/maintenance-plan-supplies/{link['id']}", json={"default_quantity": 5}
    ).json()
    assert updated["default_quantity"] == 5

    response = client.delete(f"/api/maintenance-plan-supplies/{link['id']}")
    assert response.status_code == 204
    assert client.get(f"/api/maintenance-plan-supplies/{link['id']}").status_code == 404


def test_create_maintenance_plan_supply_with_missing_plan_is_404():
    supply = client.post("/api/supplies", json={"name": "Gasket", "sku": None}).json()

    response = client.post(
        "/api/maintenance-plan-supplies",
        json={"maintenance_plan_id": 999, "supply_id": supply["id"]},
    )
    assert response.status_code == 404


def test_create_maintenance_plan_supply_with_missing_supply_is_404():
    _, plan = _make_asset_and_plan()

    response = client.post(
        "/api/maintenance-plan-supplies",
        json={"maintenance_plan_id": plan["id"], "supply_id": 999},
    )
    assert response.status_code == 404


def test_deleting_supply_cascades_to_plan_supply_link():
    _, plan = _make_asset_and_plan()
    supply = client.post("/api/supplies", json={"name": "Gasket", "sku": None}).json()
    link = client.post(
        "/api/maintenance-plan-supplies",
        json={"maintenance_plan_id": plan["id"], "supply_id": supply["id"]},
    ).json()

    response = client.delete(f"/api/supplies/{supply['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/maintenance-plan-supplies/{link['id']}").status_code == 404
