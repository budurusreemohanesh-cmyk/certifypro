"""FastAPI Application entrypoint for CertifyPro Backend."""

import logging
from contextlib import asynccontextmanager
from typing import Dict, Any, AsyncGenerator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.logging_config import setup_logging
from app.routers import auth, batches, check_in, club, id_cards, overview, templates, verify, settings as settings_router
from app.services.clubs import delete_expired_demos, ensure_open_workspace

# Initialize structured logging
setup_logging(settings.LOG_LEVEL)
logger = logging.getLogger("certifypro.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize database tables on application startup."""
    import app.db as db_module
    db_module.init_db()
    db_module.fail_interrupted_batches()
    with db_module.SessionLocal() as db:
        id_cards.ensure_built_in_templates(db)
        delete_expired_demos(db)
        if not settings.LOGIN_REQUIRED:
            ensure_open_workspace(db, built_in=[id_cards.STARTER_TEMPLATE_NAME])
            logger.warning("Login is off: everyone who can open this app sees everything in it. Set LOGIN_REQUIRED=true to change that.")
    logger.info("Application startup complete — database ready")
    yield


app = FastAPI(
    title="CertifyPro",
    version="1.0.0",
    description="Event ID cards and certificates from a spreadsheet",
    lifespan=lifespan
)


# CORS Configuration allowing all local origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS if settings.CORS_ORIGINS else ["*"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(auth.router, prefix="/auth", tags=["Accounts"])
app.include_router(club.router, prefix="/club", tags=["Club"])
app.include_router(overview.router, prefix="/overview", tags=["Overview"])
app.include_router(check_in.router, prefix="/check-in", tags=["Check-in"])
app.include_router(templates.router, prefix="/templates", tags=["Templates"])
app.include_router(batches.router, prefix="/batches", tags=["Batches"])
app.include_router(verify.router, prefix="/verify", tags=["Verification"])
app.include_router(id_cards.router, prefix="/id-cards", tags=["ID Cards"])
app.include_router(settings_router.router, prefix="/settings", tags=["Settings"])



@app.get("/health")
def health_check() -> Dict[str, Any]:
    """Health check endpoint proving configuration loading.

    Returns:
        Dict containing the status.
    """
    logger.info("Health check endpoint called")
    return {"status": "ok"}
