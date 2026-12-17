from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.api.ws import ws_router
from app.core.config import get_env_settings
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("spontaneous_api_starting")
    yield
    logger.info("spontaneous_api_stopping")


def create_app() -> FastAPI:
    env = get_env_settings()
    app = FastAPI(
        title="Spontaneous API",
        description="Location-based activity discovery platform with H3 spatial indexing, AI vibe classification, and real-time cell-level presence.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=env.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    app.include_router(ws_router)
    return app


app = create_app()
