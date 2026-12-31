from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.assistant import router as assistant_router
from app.api.routes.auth_and_prefs import dash_router, prefs_router, router as auth_router
from app.api.routes.books import router as books_router
from app.api.routes.discovery_and_security import (
    analytics_router,
    know_router,
    rec_router,
    sec_router,
)
from app.api.routes.teach_and_summaries import summary_router, teach_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.rate_limit import client_ip, rate_limiter
from app.db.base import Base
from app.db.session import engine
from app.models import *  # noqa: F401, F403
from app.services.vector_store import vector_store

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="BookMentor AI API",
    description="Backend API for BookMentor AI — full-stack RAG book learning platform & isolated AI Security Lab.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def global_rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        try:
            rate_limiter.check(f"api:{client_ip(request)}", settings.RATE_LIMIT_PER_MINUTE)
        except Exception as exc:
            status_code = getattr(exc, "status_code", 429)
            detail = getattr(exc, "detail", "Rate limit exceeded.")
            return JSONResponse(status_code=status_code, content={"detail": detail})
    return await call_next(request)


@app.get("/api/v1/health", tags=["system"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "vector_store": vector_store.engine_name,
        "database_dialect": engine.dialect.name,
        "allowed_formats": settings.ALLOWED_EXTENSIONS,
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
    }


prefix = settings.API_V1_PREFIX
app.include_router(auth_router, prefix=prefix)
app.include_router(prefs_router, prefix=prefix)
app.include_router(dash_router, prefix=prefix)
app.include_router(books_router, prefix=prefix)
app.include_router(assistant_router, prefix=prefix)
app.include_router(teach_router, prefix=prefix)
app.include_router(summary_router, prefix=prefix)
app.include_router(rec_router, prefix=prefix)
app.include_router(know_router, prefix=prefix)
app.include_router(analytics_router, prefix=prefix)
app.include_router(sec_router, prefix=prefix)
