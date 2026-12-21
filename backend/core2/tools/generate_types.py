"""Generate deterministic TypeScript contracts from the *actual* Core 2.0 OpenAPI schema.

Run from repository root:
    python backend/core2/tools/generate_types.py
    python backend/core2/tools/generate_types.py --check

No model, ComfyUI process, or HTTP server is started.
"""
import argparse
import json
from pathlib import Path

from studio_core.app import create_app

CORE = Path(__file__).resolve().parents[1]
ROOT = CORE.parents[1]
OUTPUT = ROOT / "frontend" / "src" / "api" / "generated" / "core2.ts"

def ts_type(schema):
    if not schema:
        return "unknown"
    if "$ref" in schema:
        name = schema["$ref"].split("/")[-1]
        return f'components["schemas"][{json.dumps(name)}]'
    if "anyOf" in schema or "oneOf" in schema:
        options = schema.get("anyOf", schema.get("oneOf"))
        return " | ".join(ts_type(option) for option in options)
    if "allOf" in schema:
        return " & ".join(ts_type(option) for option in schema["allOf"])
    if "enum" in schema:
        return " | ".join(json.dumps(item, ensure_ascii=False) for item in schema["enum"])
    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)
    kind = schema.get("type")
    if isinstance(kind, list):
        return " | ".join(ts_type({**schema, "type": item}) for item in kind)
    if kind == "array":
        return f"({ts_type(schema.get('items'))})[]"
    if kind == "object" or "properties" in schema:
        required = set(schema.get("required", []))
        parts = []
        for key, value in sorted(schema.get("properties", {}).items()):
            optional = "" if key in required else "?"
            parts.append(f"{json.dumps(key)}{optional}: {ts_type(value)};")
        if schema.get("additionalProperties") is True:
            parts.append("[key: string]: unknown;")
        elif isinstance(schema.get("additionalProperties"), dict):
            parts.append(f"[key: string]: {ts_type(schema['additionalProperties'])};")
        return "{ " + " ".join(parts) + " }" if parts else "Record<string, unknown>"
    return {"string": "string", "integer": "number", "number": "number",
            "boolean": "boolean", "null": "null"}.get(kind, "unknown")


def generate(spec):
    lines = [
        "/* GENERATED FILE — DO NOT EDIT. Run python backend/core2/tools/generate_types.py */",
        "/* Source: studio_core.app.create_app().openapi() */",
        "",
        "export interface components {",
        "  schemas: {",
    ]
    for name, schema in sorted(spec.get("components", {}).get("schemas", {}).items()):
        lines.append(f"    {json.dumps(name)}: {ts_type(schema)};")
    lines += ["  };", "}", "", "export interface paths {"]
    for path, path_item in sorted(spec.get("paths", {}).items()):
        lines.append(f"  {json.dumps(path)}: {{")
        for method in ("get", "post", "put", "patch", "delete", "head", "options"):
            if method not in path_item:
                continue
            op = path_item[method]
            lines.append(f"    {method}: {{")
            lines.append(f"      operationId: {json.dumps(op.get('operationId', ''))};")
            lines.append("      responses: {")
            for status, response in sorted(op.get("responses", {}).items()):
                content = response.get("content", {})
                if "application/json" in content:
                    kind = ts_type(content["application/json"].get("schema", {}))
                else:
                    kind = "void"
                lines.append(f"        {json.dumps(str(status))}: {kind};")
            lines += ["      };", "    };"]
        lines.append("  };")
    lines += ["}", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    expected = generate(create_app().openapi())
    if args.check:
        if not args.output.exists() or args.output.read_text(encoding="utf-8") != expected:
            parser.exit(1, f"Outdated generated Core 2.0 contract: {args.output}\n")
        print("Core 2.0 TypeScript contract matches OpenAPI.")
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(expected, encoding="utf-8", newline="\n")
    print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
