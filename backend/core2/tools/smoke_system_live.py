"""Non-destructive System module smoke check against the running 2D Studio host.

Example (after enabling STUDIO_CORE_SYSTEM_OVERVIEW=1 and restarting Studio):
  python backend/core2/tools/smoke_system_live.py --base-url http://127.0.0.1

For LAN authorization use --base-url http://<LAN-IP> and set environment
STUDIO_SMOKE_BASIC_USER and STUDIO_SMOKE_BASIC_PASSWORD.

No POST calls are made; PC restart, shutdown and ComfyUI actions are untouched.
"""
import argparse
import base64
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PATHS = (
    "/api/v1/system/health",
    "/api/v1/system/overview",
    "/api/v1/system/power/readiness",
)


def inspect(base_url: str, *, username: str = "", password: str = "") -> list[str]:
    parsed = urlsplit(base_url)
    if parsed.scheme != "http" or not parsed.hostname or parsed.path not in ("", "/"):
        raise ValueError("Use a root http://hostname[:port] URL only")
    # Intentionally do not follow externally controlled redirects or issue writes.
    origin = base_url.rstrip("/")
    findings = []
    for path in PATHS:
        headers = {"Accept": "application/json"}
        if username and password:
            token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        request = Request(origin + path, headers=headers, method="GET")
        try:
            with urlopen(request, timeout=8) as response:
                status = response.status
                body = json.load(response)
        except HTTPError as exc:
            raise RuntimeError(f"{path}: HTTP {exc.code} (check Core opt-in/auth)") from None
        except (URLError, TimeoutError, ValueError) as exc:
            raise RuntimeError(f"{path}: connection or JSON error ({type(exc).__name__})") from None
        if status != 200 or not isinstance(body, dict):
            raise RuntimeError(f"{path}: expected 200 JSON object")
        if path.endswith("/health"):
            if body.get("status") != "ok" or body.get("service") != "2d-studio-core":
                raise RuntimeError(f"{path}: Core health contract mismatch")
        elif path.endswith("/overview"):
            expected = {
                "running", "comfy_available", "comfy_busy", "queued_jobs",
                "watchdog_available", "training_active",
            }
            if set(body) != expected or type(body["queued_jobs"]) is not int:
                raise RuntimeError(f"{path}: typed System overview mismatch")
        else:
            expected = {"running", "side_job_running", "queued_jobs", "requires_force"}
            if set(body) != expected or type(body["queued_jobs"]) is not int:
                raise RuntimeError(f"{path}: typed power preflight mismatch")
        findings.append(f"PASS {path}: {status} (contract valid)")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1")
    args = parser.parse_args()
    try:
        lines = inspect(
            args.base_url,
            username=os.environ.get("STUDIO_SMOKE_BASIC_USER", ""),
            password=os.environ.get("STUDIO_SMOKE_BASIC_PASSWORD", ""),
        )
    except (ValueError, RuntimeError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    print("PASS: no destructive POST requests were sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
