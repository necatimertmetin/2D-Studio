"""Generate a typed frontend API path map from the authoritative Python registry.

This tool parses a Python literal with ast.literal_eval and never imports the
running backend, ComfyUI, or process-management modules.
"""
import argparse
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "backend" / "server" / "v1_routes.py"
OUTPUT = ROOT / "frontend" / "src" / "api" / "generated" / "v1Paths.ts"


def load_routes() -> dict[str, str]:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"), filename=str(SOURCE))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "V1_COMPAT_PATHS"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if not isinstance(value, dict):
                raise TypeError("V1_COMPAT_PATHS must be a literal dictionary")
            return value
    raise ValueError("V1_COMPAT_PATHS was not found")


def generate(routes: dict[str, str]) -> str:
    lines = [
        "/* GENERATED FROM backend/server/v1_routes.py — DO NOT EDIT. */",
        "/* These are live aiohttp compatibility aliases, not typed FastAPI contracts. */",
        "export const v1Paths: Readonly<Record<string, string>> = {",
    ]
    for old, new in sorted(routes.items()):
        lines.append(f"  {json.dumps(old)}: {json.dumps(new)},")
    return "\n".join([*lines, "};", ""])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = generate(load_routes())
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != expected:
            parser.exit(1, "Outdated frontend API map. Run tools/export_v1_paths.py\n")
        return
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(expected, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
