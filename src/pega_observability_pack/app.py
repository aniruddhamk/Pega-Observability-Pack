from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from fastapi.responses import JSONResponse

from .config import Settings
from .service import ObservabilityExporter


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings.from_env()
    exporter = ObservabilityExporter(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = resolved_settings
        app.state.exporter = exporter
        if resolved_settings.has_sources:
            await exporter.scrape(force=True)
        yield

    app = FastAPI(
        title="Pega Observability Pack",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.get("/")
    async def root() -> dict[str, object]:
        return exporter.status()

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        ready, payload = exporter.readiness()
        status_code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(content=payload, status_code=status_code)

    @app.get("/metrics")
    async def metrics() -> Response:
        snapshot = await exporter.scrape()
        return Response(
            content=snapshot.rendered_metrics,
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    return app
