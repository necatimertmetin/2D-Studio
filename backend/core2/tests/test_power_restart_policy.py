"""No shutdown, subprocess or OS operation may occur while checking restart consent."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from server.power_policy import check_restart_confirmation  # noqa: E402


def decide(**overrides):
    values = dict(
        expected_token="single-use-secret",
        provided_token="single-use-secret",
        issued_at=100.0,
        now=103.0,
        token_ttl=60,
        minimum_hold=3.0,
        already_scheduled=False,
        busy=False,
        force=False,
    )
    values.update(overrides)
    return check_restart_confirmation(**values)


def test_valid_confirmation_is_authorized_but_does_not_reboot():
    result = decide()
    assert result.allowed and result.consume_token and result.message is None


def test_expired_or_invalid_token_never_authorizes():
    for changes in (
        {"provided_token": "bad"},
        {"provided_token": None},
        {"provided_token": 42},
        {"expected_token": None},
        {"now": 161.1},
        {"now": 99.0},  # a backwards clock must not defeat hold-to-confirm
    ):
        result = decide(**changes)
        assert not result.allowed and not result.consume_token
        assert "geçersiz" in result.message


def test_too_short_press_consumes_valid_token():
    result = decide(now=102.0)
    assert not result.allowed and result.consume_token
    assert "uzun" in result.message


def test_existing_plan_consumes_token_and_rejects():
    result = decide(already_scheduled=True)
    assert not result.allowed and result.consume_token
    assert "planlı" in result.message


def test_running_work_requires_explicit_boolean_force():
    for force in (False, None, "true", 1):
        result = decide(busy=True, force=force is True)
        assert not result.allowed and result.consume_token
    assert decide(busy=True, force=True).allowed


def test_old_hold_tolerance_and_expiration_boundaries_are_preserved():
    assert decide(now=102.7).allowed
    assert not decide(now=102.69).allowed
    assert decide(now=160.0).allowed
    assert not decide(now=160.001).allowed
