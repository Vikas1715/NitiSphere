import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, agents, auth, comments, documents, me, projects, reports, team
from app.core.config import get_settings, validate_production_settings

settings = get_settings()
validate_production_settings(settings)
logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ria")

@asynccontextmanager
async def lifespan(_app):
    from app.core.config import env_override_warnings
    for w in env_override_warnings():
        log.error("CONFIGURATION OVERRIDE: %s. Clear it with: .\\scripts\\verify_setup.ps1 -ClearOverrides (then restart).", w)
    from app.core.config import production_warnings
    for w in production_warnings(settings):
        log.warning("PRODUCTION CONFIG: %s", w)
    if settings.AUTH_MODE == "dev":
        log.error("AUTH_MODE=dev is ACTIVE: anyone can sign in with any email and no password. This is for local demos only.")
    log.info("AI mode: %s | auth: %s | storage: %s", "MOCK (samples only)" if settings.AI_MOCK_MODE else "real providers", settings.AUTH_MODE, settings.STORAGE_BACKEND)
    stop = threading.Event()
    th = None
    if settings.EMBEDDED_WORKER and not settings.JOBS_INLINE:
        from app.jobs import handlers  # noqa: F401
        from app.jobs.queue import recover_stale, worker_loop
        try:
            recover_stale()
        except Exception as e:  # tables may not exist yet on a brand new DB
            log.warning("Stale job recovery skipped: %s", type(e).__name__)
        th = threading.Thread(target=worker_loop, args=(stop,), daemon=True, name="job-worker")
        th.start()
    yield
    stop.set()


app = FastAPI(title=f"{settings.APP_NAME} API", version="2.1.0", lifespan=lifespan,
              docs_url=None if settings.is_production else "/docs", redoc_url=None, openapi_url=None if settings.is_production else "/openapi.json")

app.add_middleware(GZipMiddleware, minimum_size=1024)   # JSON stage outputs and lists compress ~5-10x
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.error("Unhandled error on %s %s: %s", request.method, request.url.path, type(exc).__name__)  # no bodies/secrets
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


if settings.DATABASE_URL.startswith("sqlite"):  # dev/test convenience only; Postgres uses Alembic migrations
    from app.database.session import Base, engine
    from app import models as _models  # noqa: F401
    Base.metadata.create_all(engine)


@app.get("/health")
def health():
    return {"status": "ok"}


for r in (auth.router, me.router, projects.router, team.router, comments.router, documents.router, agents.router, reports.router, admin.router):
    app.include_router(r)
