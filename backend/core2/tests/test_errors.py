"""All failure modes return the stable public Core 2.0 error envelope."""
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from studio_core.app import create_app
from studio_core.errors import ServiceError


def test_unmatched_route_is_typed_404():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_service_error_has_stable_envelope():
    app = create_app()

    @app.get("/probe")
    def probe():
        raise ServiceError("model_missing", "Model not installed", 409)

    with TestClient(app) as client:
        response = client.get("/probe")
    assert response.status_code == 409
    assert response.json() == {
        "error": {"code": "model_missing", "message": "Model not installed"}
    }


def test_http_error_preserves_auth_headers():
    app = create_app()

    @app.get("/probe")
    def probe():
        raise HTTPException(401, detail="Sign in required", headers={"WWW-Authenticate": "Basic"})

    with TestClient(app) as client:
        response = client.get("/probe")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Basic"
    assert response.json()["error"]["code"] == "unauthorized"


def test_invalid_request_does_not_echo_submitted_data():
    app = create_app()

    class Payload(BaseModel):
        count: int

    @app.post("/probe")
    def probe(payload: Payload):
        return payload

    with TestClient(app) as client:
        response = client.post("/probe", json={"count": "private secret"})
    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "validation_error", "message": "Request validation failed"}
    }
    assert "private secret" not in response.text


def test_unhandled_error_does_not_leak_exception():
    app = create_app()

    @app.get("/probe")
    def probe():
        raise RuntimeError("sensitive local path")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/probe")
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error"}
    }
    assert "sensitive local path" not in response.text
