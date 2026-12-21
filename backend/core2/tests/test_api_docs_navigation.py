"""The System UI links directly to the single versioned Swagger entrypoint."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "frontend" / "src" / "pages" / "system" / "SystemPage.tsx"
SWAGGER = ROOT / "frontend" / "static" / "api-swagger.html"


def test_system_button_uses_versioned_docs_and_create_button_visuals():
    page = SYSTEM.read_text(encoding="utf-8")
    assert 'href="/api/v1/docs"' in page
    assert 'href="/api/docs"' not in page
    assert "clipPath:" in page
    assert 't("system.docs")' in page
    for language in ("en", "tr"):
        catalog = ROOT / "frontend" / "public" / "locales" / language / "common.json"
        assert json.loads(catalog.read_text(encoding="utf-8"))["system"]["docs"].strip()


def test_swagger_keeps_legacy_collection_without_old_index():
    page = SWAGGER.read_text(encoding="utf-8")
    assert 'href="/api/v1/docs/theme.css"' in page
    assert '"/api/v1/legacy/openapi.json"' in page
    assert 'href="/api/docs"' not in page
    assert 'value="compat"' in page
    assert 'value="legacy"' in page
    assert 'value="core"' in page
