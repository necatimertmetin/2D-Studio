"""Small typed API slice with explicit dependency injection."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictBool

from studio_core.errors import ErrorResponse
from studio_core.modules.system.service import SystemService, get_system_service

router = APIRouter(prefix="/system", tags=["system"])


class HealthResponse(BaseModel):
    status: str
    service: str


@router.get("/health", response_model=HealthResponse, operation_id="getSystemHealth")
def health(service: Annotated[SystemService, Depends(get_system_service)]) -> HealthResponse:
    return HealthResponse.model_validate(service.health().__dict__)


class SystemStatusResponse(BaseModel):
    """Sanitized status view; no raw jobs, prompts, private paths or logs."""

    running: bool
    comfy_available: bool | None
    comfy_busy: bool | None
    queued_jobs: int
    watchdog_available: bool
    training_active: bool


@router.get(
    "/status",
    response_model=SystemStatusResponse,
    operation_id="getSystemStatus",
    responses={
        503: {"model": ErrorResponse, "description": "Live status provider is not connected"}
    },
)
async def status(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> SystemStatusResponse:
    result = await service.status()
    return SystemStatusResponse.model_validate(result.__dict__)


@router.get(
    "/overview",
    response_model=SystemStatusResponse,
    operation_id="getSystemOverview",
    responses={
        503: {"model": ErrorResponse, "description": "Live status provider is not connected"}
    },
)
async def overview(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> SystemStatusResponse:
    """Small public system summary, served in-process when opted into legacy host."""
    result = await service.status()
    return SystemStatusResponse.model_validate(result.__dict__)


class PowerReadinessResponse(BaseModel):
    """Preflight only: never grants permission or schedules a restart."""

    running: bool
    side_job_running: bool
    queued_jobs: int
    requires_force: bool


@router.get(
    "/power/readiness",
    response_model=PowerReadinessResponse,
    operation_id="getSystemPowerReadiness",
    responses={
        503: {"model": ErrorResponse, "description": "Live status provider is not connected"}
    },
)
async def power_readiness(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> PowerReadinessResponse:
    result = await service.power_readiness()
    return PowerReadinessResponse.model_validate(result.__dict__)


class CommandResult(BaseModel):
    ok: bool
    geri_sn: int | None = None


class RestartRequest(BaseModel):
    jeton: str = Field(min_length=1, max_length=256)
    zorla: StrictBool = False


class PrepareResult(BaseModel):
    jeton: str
    tut_sn: float
    mesgul: list[str]
    geri_sn: int


@router.post(
    "/commands/power/prepare",
    response_model=PrepareResult,
    operation_id="prepareSystemRestart",
    responses={503: {"model": ErrorResponse}},
)
async def prepare_restart(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> PrepareResult:
    return PrepareResult.model_validate(await service.command("power_prepare"))


@router.post(
    "/commands/power/restart",
    response_model=CommandResult,
    operation_id="requestSystemRestart",
    responses={409: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def restart_pc(
    body: RestartRequest,
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    # Validation is intentional; the provider uses the original aiohttp
    # request under the existing LAN auth and one-use token guard.
    _ = body
    return CommandResult.model_validate(await service.command("power_restart"))


@router.post(
    "/commands/power/cancel",
    response_model=CommandResult,
    operation_id="cancelSystemRestart",
    responses={503: {"model": ErrorResponse}},
)
async def cancel_restart(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    return CommandResult.model_validate(await service.command("power_cancel"))


@router.post(
    "/commands/comfy/restart",
    response_model=CommandResult,
    operation_id="restartSystemComfy",
    responses={503: {"model": ErrorResponse}},
)
async def restart_comfy(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    return CommandResult.model_validate(await service.command("comfy_restart"))


@router.post(
    "/commands/comfy/stop",
    response_model=CommandResult,
    operation_id="stopSystemComfy",
    responses={503: {"model": ErrorResponse}},
)
async def stop_comfy(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    return CommandResult.model_validate(await service.command("comfy_stop"))


@router.post(
    "/commands/server/restart",
    response_model=CommandResult,
    operation_id="restartSystemServer",
    responses={409: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def restart_server(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    return CommandResult.model_validate(await service.command("server_restart"))


@router.post(
    "/commands/all/restart",
    response_model=CommandResult,
    operation_id="restartSystemAll",
    responses={409: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def restart_all(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    return CommandResult.model_validate(await service.command("all_restart"))


@router.post(
    "/commands/all/shutdown",
    response_model=CommandResult,
    operation_id="shutdownSystemAll",
    responses={403: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def shutdown_all(
    service: Annotated[SystemService, Depends(get_system_service)],
) -> CommandResult:
    return CommandResult.model_validate(await service.command("all_shutdown"))
