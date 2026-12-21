"""System domain services, without importing GPU runtime or legacy server code."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from studio_core.errors import ServiceError

# An explicit async dependency, provided by the eventual same-process host.
# Never call localhost HTTP to obtain a snapshot from inside the backend.
StatusProvider = Callable[[], Awaitable[dict[str, Any]]]
CommandProvider = Callable[[str], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class HealthStatus:
    status: str = "ok"
    service: str = "2d-studio-core"


@dataclass(frozen=True)
class SystemStatus:
    running: bool
    comfy_available: bool | None
    comfy_busy: bool | None
    queued_jobs: int
    watchdog_available: bool
    training_active: bool


def status_from_snapshot(snapshot: dict[str, Any]) -> SystemStatus:
    """Convert the existing status snapshot to a small, stable public DTO.

    Exclude logs, filesystem paths, prompt contents and private queue details.
    """
    if not isinstance(snapshot, dict):
        raise ServiceError("invalid_status", "Invalid system status data", 502)
    queue = snapshot.get("sira")
    if not isinstance(queue, list):
        raise ServiceError("invalid_status", "Invalid system status data", 502)

    def optional_bool(key: str) -> bool | None:
        value = snapshot.get(key)
        return value if isinstance(value, bool) else None

    return SystemStatus(
        running=snapshot.get("calisiyor") is True,
        comfy_available=optional_bool("comfy_erisilebilir"),
        comfy_busy=optional_bool("comfy_mesgul"),
        queued_jobs=len(queue),
        watchdog_available=isinstance(snapshot.get("bekci"), dict),
        training_active=snapshot.get("lora_egitim") is True,
    )


@dataclass(frozen=True)
class PowerReadiness:
    """Read-only preview of work that requires force confirmation.

    This is not authorization to reboot. Legacy token, hold, OS and
    origin checks still guard the actual power operation.
    """
    running: bool
    side_job_running: bool
    queued_jobs: int
    requires_force: bool


def power_readiness_from_snapshot(snapshot: dict[str, Any]) -> PowerReadiness:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("sira"), list):
        raise ServiceError("invalid_status", "Invalid system status data", 502)
    side = snapshot.get("yan")
    running = snapshot.get("calisiyor") is True
    side_running = isinstance(side, dict) and side.get("calisiyor") is True
    queued = len(snapshot["sira"])
    return PowerReadiness(running, side_running, queued, running or side_running or queued > 0)


class SystemService:
    def __init__(
        self,
        status_provider: StatusProvider | None = None,
        command_provider: CommandProvider | None = None,
    ):
        self._status_provider = status_provider
        self._command_provider = command_provider

    def health(self) -> HealthStatus:
        return HealthStatus()

    async def status(self) -> SystemStatus:
        if self._status_provider is None:
            # Fail closed: the isolated FastAPI instance is not connected to
            # the user's live engine or its LAN auth boundary.
            raise ServiceError(
                "status_unavailable",
                "Live system status is not connected to this Core instance",
                503,
            )
        return status_from_snapshot(await self._status_provider())

    async def power_readiness(self) -> PowerReadiness:
        if self._status_provider is None:
            raise ServiceError(
                "status_unavailable",
                "Live system status is not connected to this Core instance",
                503,
            )
        return power_readiness_from_snapshot(await self._status_provider())

    async def command(self, action: str) -> dict[str, Any]:
        if self._command_provider is None:
            raise ServiceError(
                "command_unavailable",
                "System commands are not connected to this Core instance",
                503,
            )
        return await self._command_provider(action)


def get_system_service() -> SystemService:
    return SystemService()
