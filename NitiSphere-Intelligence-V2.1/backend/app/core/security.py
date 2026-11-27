"""JWT verification (Supabase Auth) and the current-user dependency."""
import time
from datetime import datetime, timezone
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models import Profile

bearer = HTTPBearer(auto_error=False)


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{url.rstrip('/')}/auth/v1/.well-known/jwks.json", cache_keys=True)


def decode_token(token: str) -> dict:
    s = get_settings()
    try:
        if s.AUTH_MODE == "dev":
            return jwt.decode(token, s.DEV_AUTH_SECRET, algorithms=["HS256"], audience="authenticated")
        alg = jwt.get_unverified_header(token).get("alg", "HS256")
        if alg == "HS256":
            if not s.SUPABASE_JWT_SECRET:
                raise HTTPException(500, "Server auth is not configured (SUPABASE_JWT_SECRET)")
            return jwt.decode(token, s.SUPABASE_JWT_SECRET, algorithms=["HS256"], audience="authenticated")
        if not s.SUPABASE_URL:
            raise HTTPException(500, "Server auth is not configured (SUPABASE_URL)")
        if alg not in ("ES256", "RS256", "EdDSA"):
            raise HTTPException(401, "Invalid authentication token")
        key = _jwks_client(s.SUPABASE_URL).get_signing_key_from_jwt(token).key
        return jwt.decode(token, key, algorithms=[alg], audience="authenticated")
    except HTTPException:
        raise
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired. Please log in again.")
    except Exception:
        raise HTTPException(401, "Invalid authentication token")


def make_dev_token(user_id: str, email: str, full_name: str = "", ttl: int = 60 * 60 * 12) -> str:
    """Issue a token for AUTH_MODE=dev and for automated tests only."""
    s = get_settings()
    now = int(time.time())
    payload = {"sub": user_id, "email": email, "aud": "authenticated", "iat": now, "exp": now + ttl,
               "user_metadata": {"full_name": full_name}}
    return jwt.encode(payload, s.DEV_AUTH_SECRET, algorithm="HS256")



def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> Profile:
    if not creds:
        raise HTTPException(401, "Not authenticated")

    claims = decode_token(creds.credentials)
    uid = claims.get("sub")
    email = (claims.get("email") or "").strip().lower()

    if not uid or not email:
        raise HTTPException(401, "Token is missing subject or email")

    s = get_settings()
    meta = claims.get("user_metadata") or {}

    # First find profile using Supabase user ID.
    user = db.get(Profile, uid)

    # If ID doesn't match, check whether this email already has a profile.
    if not user:
        user = (
            db.query(Profile)
            .filter(Profile.email == email)
            .first()
        )

    if not user:
        user = Profile(
            id=uid,
            email=email,
            full_name=meta.get("full_name", "") or "",
            organisation=meta.get("organisation", "") or "",
            role="admin" if email in s.admin_emails else "user",
            is_active=True,
        )
        db.add(user)
    else:
        # Preserve existing profile ID and role.
        # Only promote to admin when explicitly configured.
        if email in s.admin_emails and user.role != "admin":
            user.role = "admin"

        # Update email only if needed.
        if user.email != email:
            user.email = email

    if not user.is_active:
        raise HTTPException(403, "This account has been deactivated")

    now = datetime.now(timezone.utc)

    if (
        not user.last_login_at
        or (now - user.last_login_at.replace(tzinfo=timezone.utc)).total_seconds() > 600
    ):
        user.last_login_at = now

    if db.new or db.dirty:
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise

    request.state.user = user
    return user



def require_admin(user: Profile = Depends(get_current_user)) -> Profile:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    return user
