"""Publish the current Core 2.0 OpenAPI schema for the legacy server's read-only docs.

Run from backend/core2:
  python tools/export_openapi.py
  python tools/export_openapi.py --check
"""
import argparse
import json
from pathlib import Path

from studio_core.app import create_app

REPO = Path(__file__).resolve().parents[3]
OUTPUT = REPO / "frontend" / "static" / "core2-openapi.json"


def generate() -> str:
    return json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = generate()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != expected:
            parser.exit(1, "Core 2.0 OpenAPI snapshot outdated. Run tools/export_openapi.py\n")
        return
    OUTPUT.write_text(expected, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
