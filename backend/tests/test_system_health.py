from fastapi.testclient import TestClient

from app.main import app


def test_version_endpoint_reports_release_version():
    client = TestClient(app)
    response = client.get("/version")

    assert response.status_code == 200
    assert response.json()["application"] == "Lepto Research Manager"
    assert response.json()["version"] == "1.0.0"
    assert "release_mode" in response.json()


def test_health_endpoint_is_safe_and_reports_migration_state():
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["backend"] == "running"
    assert payload["database"] in {"reachable", "unreachable"}
    assert payload["migrations"].keys() == {"current", "expected", "ok"}
    assert "postgresql://" not in str(payload).lower()
    assert "password" not in str(payload).lower()
