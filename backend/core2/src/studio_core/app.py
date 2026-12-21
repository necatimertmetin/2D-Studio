"""Application factory. Not wired into the existing aiohttp deployment."""
from fastapi import FastAPI

from studio_core.errors import install_error_handlers
from studio_core.modules.system.router import router as system_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="2D Studio Core API",
        description="Experimental isolated Core 2.0 API. Does not manage GPU or legacy jobs.",
        version="0.1.0",
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
        redoc_url=None,
    )
    install_error_handlers(app)
    app.include_router(system_router, prefix="/api/v1")
    return app


app = create_app()
