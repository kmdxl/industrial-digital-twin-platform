from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.api.factory_calendars import router as factory_calendars_router
from app.api.factory_model_versions import router as factory_model_versions_router
from app.api.factory_models import router as factory_model_router
from app.api.factory_products import router as factory_products_router
from app.api.factory_synthetic import router as factory_synthetic_router
from app.api.factory_templates import router as factory_template_router
from app.api.routes import router
from app.config import Settings, get_settings
from app.database import build_engine, build_session_factory


def create_app(settings: Settings | None = None, engine_override: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = engine_override or build_engine(settings.database_url)
    session_factory = build_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        if engine_override is None:
            engine.dispose()

    app = FastAPI(
        title="Industrial Digital Twin Platform API",
        version="0.1.0-m1b",
        docs_url="/api/docs" if settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.environment != "production" else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    @app.exception_handler(RequestValidationError)
    async def safe_validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Do not echo submitted values: validation errors can contain passwords or setup tokens.
        safe_errors = [
            {
                "loc": item.get("loc"),
                "msg": item.get("msg"),
                "type": item.get("type"),
            }
            for item in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": safe_errors})

    @app.get("/health/live")
    def health_live() -> dict:
        return {"status": "alive"}

    @app.get("/health/ready")
    def health_ready() -> dict:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ready"}

    app.include_router(router)
    app.include_router(factory_model_router)
    app.include_router(factory_products_router)
    app.include_router(factory_synthetic_router)
    app.include_router(factory_template_router)
    app.include_router(factory_model_versions_router)
    app.include_router(factory_calendars_router)

    logging.getLogger("idtp").setLevel(settings.log_level.upper())
    return app


app = create_app()
