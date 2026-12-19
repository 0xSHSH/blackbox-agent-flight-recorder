"""FastAPI application entrypoint for BlackBox."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import get_settings
from app.db.session import init_db
from app.telemetry.otel_setup import setup_telemetry


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_telemetry()
    init_db()
    # Instrument FastAPI after providers are configured.
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        FastAPIInstrumentor.instrument_app(app)
    except Exception:  # noqa: BLE001
        pass
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="BlackBox — AI Agent Flight Recorder",
                  version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
        allow_headers=["*"], allow_credentials=True)
    app.include_router(router)
    return app


app = create_app()
