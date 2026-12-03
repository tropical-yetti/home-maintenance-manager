from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_create_and_list_locations():
    response = client.post("/api/locations", json={"name": "Kitchen"})
    assert response.status_code == 201
    assert response.json()["parent_location_id"] is None

    listing = client.get("/api/locations").json()
    assert any(loc["name"] == "Kitchen" for loc in listing)


def test_location_hierarchy_via_parent_location_id():
    outside = client.post("/api/locations", json={"name": "Outside area"}).json()
    garage = client.post(
        "/api/locations", json={"name": "Garage", "parent_location_id": outside["id"]}
    ).json()

    assert garage["parent_location_id"] == outside["id"]


def test_location_cannot_be_its_own_parent():
    location = client.post("/api/locations", json={"name": "Attic"}).json()

    response = client.put(
        f"/api/locations/{location['id']}",
        json={"name": "Attic", "parent_location_id": location["id"]},
    )

    assert response.status_code == 400


def test_create_location_with_missing_parent_is_404():
    response = client.post("/api/locations", json={"name": "Basement", "parent_location_id": 999})
    assert response.status_code == 404


def test_deleting_location_detaches_children_instead_of_erroring():
    outside = client.post("/api/locations", json={"name": "Backyard"}).json()
    shed = client.post(
        "/api/locations", json={"name": "Shed", "parent_location_id": outside["id"]}
    ).json()

    response = client.delete(f"/api/locations/{outside['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/locations/{shed['id']}").json()["parent_location_id"] is None


def test_create_update_delete_service_provider():
    created = client.post(
        "/api/service-providers",
        json={
            "name": "João's Plumbing",
            "specialty": "Plumbing",
            "phone": "+55 11 99999-0000",
            "email": None,
            "notes": None,
        },
    )
    assert created.status_code == 201
    provider = created.json()

    updated = client.put(
        f"/api/service-providers/{provider['id']}",
        json={
            "name": "João's Plumbing",
            "specialty": "Plumbing & Gas",
            "phone": provider["phone"],
            "email": "joao@example.com",
            "notes": "Recommended by neighbor",
        },
    ).json()
    assert updated["specialty"] == "Plumbing & Gas"
    assert updated["email"] == "joao@example.com"

    response = client.delete(f"/api/service-providers/{provider['id']}")
    assert response.status_code == 204
    assert client.get(f"/api/service-providers/{provider['id']}").status_code == 404


def test_get_missing_service_provider_is_404():
    assert client.get("/api/service-providers/999").status_code == 404
