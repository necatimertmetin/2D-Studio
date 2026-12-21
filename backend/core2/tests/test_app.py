from fastapi.testclient import TestClient

from studio_core.app import create_app
from studio_core.modules.system.service import HealthStatus, SystemService, get_system_service


def test_health():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/system/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "2d-studio-core"}


def test_openapi_contract():
    with TestClient(create_app()) as client:
        schema = client.get("/api/v1/openapi.json").json()
        docs = client.get("/api/v1/docs")
    assert schema["paths"]["/api/v1/system/health"]["get"]["operationId"] == "getSystemHealth"
    assert docs.status_code == 200


def test_service_dependency_override():
    app = create_app()

    class CustomSystem(SystemService):
        def health(self) -> HealthStatus:
            return HealthStatus(status="degraded")

    app.dependency_overrides[get_system_service] = CustomSystem
    with TestClient(app) as client:
        response = client.get("/api/v1/system/health")
    assert response.json()["status"] == "degraded"


def test_unknown_route_is_404():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/system/power")
    assert response.status_code == 404
