from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _preflight(origin):
    return client.options(
        "/api/appliances",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_cors_allows_localhost_and_lan_origins():
    """The app must be reachable from other devices on the same home network
    (e.g. a phone) without hardcoding a specific LAN IP in CORS_ORIGINS."""
    for origin in [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://192.168.1.42:5173",
        "http://10.0.0.5:8080",
        "http://172.16.0.10:5173",
    ]:
        response = _preflight(origin)
        assert response.status_code == 200, origin
        assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_unrelated_public_origin():
    response = _preflight("http://evil.example.com")
    assert response.status_code == 400
