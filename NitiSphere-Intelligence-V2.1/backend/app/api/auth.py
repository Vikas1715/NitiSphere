import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.core.security import get_current_user, make_dev_token
from app.database.session import get_db
from app.document_processing.extractors import ocr_available
from app.models import Profile
from app.schemas.api import DevLogin

router = APIRouter(prefix="/api", tags=["auth"])


@router.get("/config")
def public_config():
    s = get_settings()
    return {"auth_mode": s.AUTH_MODE, "ai_mock_mode": s.AI_MOCK_MODE, "ocr_available": ocr_available(),
            "max_upload_mb": s.MAX_UPLOAD_MB, "allowed_extensions": [".pdf", ".docx", ".txt", ".csv", ".xlsx"]}


@router.post("/auth/dev-login", dependencies=[Depends(rate_limit("devlogin", 20))])
def dev_login(body: DevLogin, db: Session = Depends(get_db)):
    """Development-only login (AUTH_MODE=dev). Disabled otherwise; startup refuses it in production."""
    s = get_settings()
    if s.AUTH_MODE != "dev" or s.is_production:
        raise HTTPException(404, "Not found")
    email = body.email.lower()
    user = db.query(Profile).filter_by(email=email).first()
    uid = user.id if user else str(uuid.uuid4())
    return {"access_token": make_dev_token(uid, email, body.full_name), "token_type": "bearer"}
