import logging
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

import app  # noqa: F401  (sys.path for ai_engine/integrations)
from app.api import analytics, auth, communities, marketplace, system
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.rate_limit import limiter
from app.models import AuditLog

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("gridly4")

settings = get_settings()
if settings.environment == "production" and (settings.jwt_secret.startswith("dev-only") or len(settings.jwt_secret) < 32):
    raise RuntimeError("Set a strong JWT_SECRET (>= 32 chars) before running in production")
app_ = FastAPI(title="Gridly4 API", version="1.0.0",
               description="Community energy management and community-to-community P2P trading coordination.")
app_.state.limiter = limiter
app_.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app_.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                    allow_methods=["*"], allow_headers=["*"])


@app_.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    err_id = uuid.uuid4().hex[:10]
    log.exception("Unhandled error %s on %s %s", err_id, request.method, request.url.path)
    try:
        db = SessionLocal()
        db.add(AuditLog(action="system.error", entity_type="request", entity_id=err_id,
                        details={"path": request.url.path, "method": request.method, "error": type(exc).__name__,
                                 "message": str(exc)[:500]}, created_at=datetime.now(UTC)))
        db.commit()
        db.close()
    except Exception:  # noqa: BLE001
        log.exception("Could not persist error log")
    return JSONResponse(status_code=500, content={"detail": f"Internal server error (reference {err_id})"})


for r in (auth.router, communities.router, marketplace.router, analytics.router, system.router):
    app_.include_router(r, prefix="/api")



@app_.get("/api/health")
def health():
    db_ok = True
    db_error = None

    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
    except Exception as exc:
        db_ok = False
        db_error = str(exc)
        log.exception("Database health check failed")

    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "database_error": db_error,
        "blockchain_mode": settings.blockchain_mode,
        "demo_mode": settings.demo_mode,
        "version": "1.0.0"
    }



app = app_  # uvicorn app.main:app
