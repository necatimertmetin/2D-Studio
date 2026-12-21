"""Pure restart confirmation policy shared by the legacy System HTTP handler.

No operating-system calls, process management, framework imports or side effects.
The eventual Core power adapter can reuse this policy without bypassing the
existing LAN authorization, one-use token or hold-to-confirm requirements.
"""
import hmac
from dataclasses import dataclass


@dataclass(frozen=True)
class RestartDecision:
    allowed: bool
    consume_token: bool
    message: str | None = None


def check_restart_confirmation(
    *,
    expected_token: str | None,
    provided_token: object,
    issued_at: float,
    now: float,
    token_ttl: float,
    minimum_hold: float,
    already_scheduled: bool,
    busy: bool,
    force: bool,
) -> RestartDecision:
    """Validate token first; token is spent before busy/scheduled checks.

    The hold tolerance is retained from the existing UI contract, and a
    backwards-moving wall clock is rejected rather than bypassing the hold.
    """
    age = now - issued_at
    invalid_token = (
        not isinstance(expected_token, str)
        or not expected_token
        or not isinstance(provided_token, str)
        or not hmac.compare_digest(provided_token, expected_token)
        or age < 0
        or age > token_ttl
    )
    if invalid_token:
        return RestartDecision(
            False, False,
            "Onay süresi doldu ya da geçersiz; düğmeyi yeniden basılı tut.",
        )
    if age < minimum_hold - 0.3:
        return RestartDecision(False, True, "Düğmeyi yeterince uzun basılı tutmadın.")
    if already_scheduled:
        return RestartDecision(False, True, "Yeniden başlatma zaten planlı.")
    if busy and not force:
        return RestartDecision(
            False, True,
            "İş çalışıyor; uyarıyı okuyup yine de devam etmen gerekir.",
        )
    return RestartDecision(True, True)
