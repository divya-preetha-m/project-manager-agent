"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db, init_db, session_scope
from .routers import auth, drafts, integrations, meetings, misc, projects, users, work_items
from .schemas import HealthOut
from .seed import seed_if_empty

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
)
logger = logging.getLogger("pm_agent")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.seed_demo_data:
        with session_scope() as db:
            seed_if_empty(db)
    logger.info("AI Project Manager API ready (ai=%s, env=%s)", settings.ai_provider, settings.environment)
    yield


app = FastAPI(
    title="AI Project Manager Agent",
    version="1.0.0",
    description=(
        "Meeting analysis, action/risk/scope extraction, Jira and GitHub consistency checks "
        "and a human approval gate. No change is written to Jira or sent to users before approval."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        raise
    duration = (time.perf_counter() - started) * 1000
    # Log metadata only - never transcript content or credentials.
    logger.info(
        "%s %s -> %s (%.0fms) request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration,
        request_id,
    )
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled API error", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check the API logs for the request id."},
    )


for router in (
    auth.router,
    users.router,
    projects.router,
    meetings.router,
    drafts.router,
    work_items.router,
    integrations.router,
    misc.router,
):
    app.include_router(router)


@app.get("/api/health", response_model=HealthOut, tags=["system"])
def health(db: Session = Depends(get_db)) -> HealthOut:
    db.execute(text("SELECT 1"))
    database = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite"
    return HealthOut(
        status="ok",
        environment=settings.environment,
        ai_provider=settings.ai_provider,
        llm_configured=settings.llm_configured,
        database=database,
    )


@app.get("/api", tags=["system"])
def api_root() -> dict:
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "docs": "/docs",
        "approval_required": True,
    }


# --- optional single-service static hosting of the built frontend -----------
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@app.get("/{full_path:path}", include_in_schema=False)
def serve_frontend(full_path: str):
    if full_path.startswith("api"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    index = DIST / "index.html"
    if not index.exists():
        return JSONResponse(
            status_code=404,
            content={"detail": "Frontend build not found. Run `npm run dev` in frontend/ or `npm run build`."},
        )
    candidate = (DIST / full_path).resolve()
    if full_path and candidate.is_file() and str(candidate).startswith(str(DIST.resolve())):
        return FileResponse(candidate)
    return FileResponse(index)
