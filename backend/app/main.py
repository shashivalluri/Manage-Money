from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes.auth import router as auth_router
from app.api.routes.categories import router as categories_router
from app.api.routes.dashboard import analytics_router, dashboard_router
from app.api.routes.intelligence import (
    ai_router,
    notifications_router,
    receipts_router,
    reports_router,
)
from app.api.routes.planning import (
    budgets_router,
    loans_router,
    savings_router,
    subscriptions_router,
)
from app.api.routes.transactions import expense_router, income_router
from app.api.routes.users import router as users_router
from app.core.config import settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.seed import seed_default_categories
from app.db.session import Base, SessionLocal, engine
from app import models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure upload directories exist
    _ = settings.upload_path
    # Ensure schema exists for local SQLite quick-start (Alembic migrations also provided)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_categories(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="MANAGE MONEY API",
    description="AI-Powered Personal Finance & Intelligent Money Management Platform",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(SlidingWindowRateLimiter)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


# Serve uploaded avatars and attachments safely
uploads_dir = settings.upload_path
app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

API_PREFIX = "/api"
for r in (
    auth_router,
    users_router,
    categories_router,
    income_router,
    expense_router,
    dashboard_router,
    analytics_router,
    budgets_router,
    savings_router,
    subscriptions_router,
    loans_router,
    ai_router,
    receipts_router,
    notifications_router,
    reports_router,
):
    app.include_router(r, prefix=API_PREFIX)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": "1.0.0",
        "ai_provider": "gemini" if settings.GEMINI_API_KEY else ("openai" if settings.OPENAI_API_KEY else "deterministic_fallback"),
    }


# Serve built React SPA when frontend/dist exists (single-port local hosting)
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "uploads/", "docs", "redoc", "openapi.json")):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
