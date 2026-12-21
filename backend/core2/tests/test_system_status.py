"""Typed System slice must fail closed and never disclose private legacy snapshot data."""
from fastapi.testclient import TestClient

from studio_core.app import create_app
from studio_core.modules.system.service import (
    SystemService,
    get_system_service,
    status_from_snapshot,
)


def test_unconnected_core_returns_503_instead_of_fake_live_status():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/system/status")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "status_unavailable"


def test_injected_async_snapshot_source_exposes_only_public_status():
    async def live_source():
        return {
            "calisiyor": True,
            "comfy_erisilebilir": True,
            "comfy_mesgul": False,
            "sira": [{"id": "secret-job", "prompt": "secret user prompt"}],
            "bekci": {"terminal": "private hardware details"},
            "lora_egitim": False,
            "log": ["sensitive local path"],
            "klasor": "C:/private/folder",
        }

    app = create_app()
    app.dependency_overrides[get_system_service] = lambda: SystemService(live_source)
    with TestClient(app) as client:
        response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    assert response.json() == {
        "running": True,
        "comfy_available": True,
        "comfy_busy": False,
        "queued_jobs": 1,
        "watchdog_available": True,
        "training_active": False,
    }
    assert "secret" not in response.text
    assert "private" not in response.text


def test_invalid_snapshot_shape_has_safe_typed_error():
    async def malformed():
        return {"sira": "not a list"}

    app = create_app()
    app.dependency_overrides[get_system_service] = lambda: SystemService(malformed)
    with TestClient(app) as client:
        response = client.get("/api/v1/system/status")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_status"


def test_missing_optional_telemetry_is_unknown_not_false_positive():
    status = status_from_snapshot({"calisiyor": False, "sira": []})
    assert status.queued_jobs == 0
    assert status.comfy_available is None
    assert status.comfy_busy is None
    assert not status.watchdog_available


def test_status_and_health_are_documented_as_separate_operations():
    schema = create_app().openapi()
    assert schema["paths"]["/api/v1/system/status"]["get"]["operationId"] == "getSystemStatus"
    assert schema["paths"]["/api/v1/system/health"]["get"]["operationId"] == "getSystemHealth"
    assert "SystemStatusResponse" in schema["components"]["schemas"]


def test_overview_contract_exists_but_isolated_instance_is_unconnected():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/system/overview")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "status_unavailable"
    schema = create_app().openapi()
    overview = schema["paths"]["/api/v1/system/overview"]["get"]
    assert overview["operationId"] == "getSystemOverview"
    assert "SystemStatusResponse" in schema["components"]["schemas"]


def test_power_readiness_is_read_only_and_reports_busy_work_without_private_data():
    async def source():
        return {
            "calisiyor": True, "yan": {"calisiyor": True},
            "sira": [{"id": "private-job", "prompt": "private prompt"}],
            "log": ["C:/secret"],
        }

    app = create_app()
    app.dependency_overrides[get_system_service] = lambda: SystemService(source)
    with TestClient(app) as client:
        response = client.get("/api/v1/system/power/readiness")
        rejected = client.post("/api/v1/system/power/readiness", json={"force": True})
    assert response.status_code == 200
    assert response.json() == {
        "running": True,
        "side_job_running": True,
        "queued_jobs": 1,
        "requires_force": True,
    }
    assert rejected.status_code == 405
    assert "private" not in response.text
    assert "secret" not in response.text


def test_power_readiness_without_provider_fails_closed():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/system/power/readiness")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "status_unavailable"


def test_power_readiness_when_idle_never_schedules_any_command():
    from studio_core.modules.system.service import power_readiness_from_snapshot

    status = power_readiness_from_snapshot({"calisiyor": False, "sira": []})
    assert not status.requires_force
    assert not status.side_job_running
    assert status.queued_jobs == 0
    assert create_app().openapi()["paths"]["/api/v1/system/power/readiness"]["get"][
        "operationId"
    ] == "getSystemPowerReadiness"
