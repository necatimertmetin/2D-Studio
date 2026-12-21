"""The live smoke gate must never send machine-control requests."""
import importlib.util
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest

MODULE = Path(__file__).resolve().parents[1] / "tools" / "smoke_system_live.py"
spec = importlib.util.spec_from_file_location("smoke_system_live", MODULE)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


class JsonResponse:
    status = 200

    def __init__(self, body):
        self.body = BytesIO(body.encode("utf-8"))

    def read(self, *args):
        return self.body.read(*args)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_smoke_checks_three_read_only_contracts():
    seen = []

    def fetch(req, timeout):
        assert timeout == 8
        assert req.get_method() == "GET"
        assert not req.headers.get("Authorization")
        seen.append(req.full_url)
        if req.full_url.endswith("/health"):
            data = '{"status":"ok","service":"2d-studio-core"}'
        elif req.full_url.endswith("/overview"):
            data = ('{"running":false,"comfy_available":true,'
                    '"comfy_busy":false,"queued_jobs":0,'
                    '"watchdog_available":true,"training_active":false}')
        else:
            data = ('{"running":false,"side_job_running":false,'
                    '"queued_jobs":0,"requires_force":false}')
        return JsonResponse(data)

    with patch.object(smoke, "urlopen", fetch):
        checks = smoke.inspect("http://127.0.0.1")
    assert len(checks) == len(seen) == 3
    assert all("/api/v1/system/" in url for url in seen)


def test_smoke_rejects_non_root_and_non_http_urls():
    for url in (
        "https://example.org", "http://localhost/api", "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            smoke.inspect(url)


def test_smoke_fails_on_untyped_legacy_response():
    with patch.object(smoke, "urlopen", return_value=JsonResponse('{"hata":"legacy"}')):
        with pytest.raises(RuntimeError, match="contract mismatch"):
            smoke.inspect("http://localhost")
