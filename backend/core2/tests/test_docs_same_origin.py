"""Documentation URLs and shipped schemas stay in sync with Core 2.0."""
from pathlib import Path

from tools.export_openapi import OUTPUT, generate

ROOT = Path(__file__).resolve().parents[3]
SWAGGER = ROOT / "frontend" / "static" / "api-swagger.html"
ROUTES = ROOT / "backend" / "server" / "api_docs.py"


def test_core_schema_snapshot_is_current():
    assert OUTPUT.read_text(encoding="utf-8") == generate()


def test_running_server_only_exposes_versioned_documentation_routes():
    source = ROUTES.read_text(encoding="utf-8")
    for route in (
        '"/api/v1/docs"', '"/api/v1/openapi.json"',
        '"/api/v1/docs/routes"', '"/api/v1/docs/theme.css"',
        '"/api/v1/legacy/openapi.json"', '"/api/v1/compat/openapi.json"',
    ):
        assert route in source
    assert 'web.get("/api/docs"' not in source
    assert 'web.get("/api/docs/swagger"' not in source
    assert "127.0.0.1:8765" not in SWAGGER.read_text(encoding="utf-8")


def test_swagger_is_read_only_and_explicitly_separates_schema_from_running_api():
    page = SWAGGER.read_text(encoding="utf-8")
    assert 'supportedSubmitMethods: []' in page
    assert 'select.value = location.pathname.startsWith("/api/v1/")' in page
    assert 'select.addEventListener("change", showSchema)' in page
    assert "the separate service is not running on this port" in page
    assert 'value="legacy"' in page
    assert 'value="core"' in page
    assert "href=" in page



def test_api_documentation_styles_reside_in_theme_directory():
    theme = ROOT / "frontend" / "src" / "theme"
    assert (theme / "apiSwagger.css").exists()
    assert not (theme / "apiDocs.css").exists()
    assert not (ROOT / "frontend" / "static" / "api-docs.html").exists()
    assert 'href="/api/v1/docs/theme.css"' in SWAGGER.read_text(encoding="utf-8")
    assert '"/api/v1/docs/theme.css"' in ROUTES.read_text(encoding="utf-8")


def test_english_live_catalogue_is_distinct_from_typed_fastapi_preview():
    swagger = SWAGGER.read_text(encoding="utf-8")
    docs = ROUTES.read_text(encoding="utf-8")
    assert 'value="compat"' in swagger
    assert "/api/v1/compat/openapi.json" in swagger
    assert '"/api/v1/compat/openapi.json"' in docs
    assert "v1_only=True" in docs
    assert "Live v1 Compatibility API" in docs
    assert "supportedSubmitMethods: []" in swagger
