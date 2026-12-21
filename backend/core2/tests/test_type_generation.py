"""OpenAPI-to-TypeScript generation is deterministic and contract-aware."""
from pathlib import Path

from studio_core.app import create_app
from tools.generate_types import OUTPUT, generate, ts_type


def test_generated_file_matches_openapi():
    assert Path(OUTPUT).read_text(encoding="utf-8") == generate(create_app().openapi())


def test_required_and_optional_properties():
    spec = {"type": "object", "required": ["id"], "properties": {
        "id": {"type": "integer"}, "name": {"type": "string"},
    }}
    assert ts_type(spec) == '{ "id": number; "name"?: string; }'


def test_references_arrays_and_nullable_fields():
    assert ts_type({"$ref": "#/components/schemas/HealthResponse"}) == (
        'components["schemas"]["HealthResponse"]'
    )
    assert ts_type({"type": "array", "items": {"type": "string"}}) == "(string)[]"
    assert ts_type({"anyOf": [{"type": "string"}, {"type": "null"}]}) == "string | null"


def test_new_openapi_endpoint_changes_generated_contract():
    spec = create_app().openapi()
    first = generate(spec)
    spec["paths"]["/api/v1/extra"] = {
        "get": {"operationId": "getExtra", "responses": {"204": {}}}
    }
    assert first != generate(spec)
    assert '"/api/v1/extra"' in generate(spec)


def test_status_unavailable_has_documented_typed_error_body():
    spec = create_app().openapi()
    for path in ("/api/v1/system/status", "/api/v1/system/overview"):
        response = spec["paths"][path]["get"]["responses"]["503"]
        schema = response["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorResponse"}
    assert '"503": components["schemas"]["ErrorResponse"]' in generate(spec)
