from fastapi.testclient import TestClient

from football_api.main import app, get_readiness


class FakeReadiness:
    def __init__(self, value: bool) -> None:
        self.value = value

    def is_ready(self) -> bool:
        return self.value


def test_health() -> None:
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_success_and_failure() -> None:
    try:
        for value, code in [(True, 200), (False, 503)]:
            app.dependency_overrides[get_readiness] = lambda: FakeReadiness(value)
            response = TestClient(app).get("/api/v1/ready")
            assert response.status_code == code
            assert response.json()["database"] is value
    finally:
        app.dependency_overrides.clear()
