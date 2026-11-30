"""KiranaVani FastAPI application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT_DIR, settings
from .db import init_db
from .routers import catalog, conversations, health, proposals, reports, setup, speech
from .services.proposals import ProposalError
from .services.speech import SpeechError

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info(
        "KiranaVani ready: interpreter=%s stt=%s shop=%s",
        settings.interpreter_mode,
        "on" if settings.stt_configured else "off",
        settings.demo_shop_name,
    )
    yield


app = FastAPI(
    title="KiranaVani API",
    version="1.0.0",
    description=(
        "Voice-first kirana billing, khata and stock. Prices, arithmetic and balances "
        "are owned by the backend; language models only extract intent and entities."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ProposalError)
async def proposal_error_handler(_request: Request, exc: ProposalError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code, **exc.extra},
    )


@app.exception_handler(SpeechError)
async def speech_error_handler(_request: Request, exc: SpeechError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code, "fallback": "text"},
    )


@app.get("/api", tags=["health"])
def api_root() -> dict:
    return {
        "name": "KiranaVani API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health",
        "demo": settings.interpreter_mode == "rules",
    }


for router in (
    health.router,
    setup.router,
    conversations.router,
    proposals.router,
    catalog.router,
    reports.router,
    speech.router,
):
    app.include_router(router, prefix="/api")

# Single-container deployment: serve the built React app when it exists.
_frontend_dist = ROOT_DIR / "frontend" / "dist"
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
