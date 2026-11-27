"""Application settings, loaded from environment variables (never hardcode secrets)."""
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    FRONTEND_ORIGINS: str = "http://localhost:5173"
    ADMIN_EMAILS: str = ""

    DATABASE_URL: str = "sqlite:///./dev.db"  # dev/test convenience only; production uses PostgreSQL

    AUTH_MODE: str = "supabase"  # supabase | dev
    SUPABASE_URL: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    DEV_AUTH_SECRET: str = "dev-only-secret-change-me-0123456789abcdef"

    STORAGE_BACKEND: str = "local"  # supabase | local
    SUPABASE_STORAGE_BUCKET: str = "ria-files"
    LOCAL_STORAGE_DIR: str = "./storage_data"
    MAX_UPLOAD_MB: int = 25
    SIGNED_URL_TTL_SECONDS: int = 300

    AI_MOCK_MODE: bool = True
    PRIMARY_PROVIDER: str = "gemini"
    FALLBACK_PROVIDER: str = "openrouter"
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    GEMINI_MODEL_HEAVY: str = "gemini-3.8-flash"
    GEMINI_MODEL_LIGHT: str = "gemini-3.5-flash-lite"
    OPENROUTER_MODEL_HEAVY: str = "google/gemma-4-31b-it:free"
    OPENROUTER_MODEL_LIGHT: str = "google/gemma-4-26b-a4b-it:free"
    GEMINI_THINKING_LEVEL: str = "low"      # gemini-3.x only: low | medium | high ("" = do not send)
    GEMINI_THINKING_HEADROOM: int = 2048    # thinking tokens count against maxOutputTokens, so add room for them
    GEMINI_TIMEOUT_SECONDS: int = 90
    OPENROUTER_TIMEOUT_SECONDS: int = 120
    GEMINI_RPM: int = 10
    GEMINI_DAILY_LIMIT: int = 200
    OPENROUTER_RPM: int = 15
    OPENROUTER_DAILY_LIMIT: int = 45
    ALLOW_PAID_MODELS: bool = False

    EXTERNAL_SEARCH_PROVIDER: str = "wikipedia"  # wikipedia | brave | none
    BRAVE_SEARCH_API_KEY: str = ""

    APP_NAME: str = "NitiSphere Intelligence"
    FRONTEND_BASE_URL: str = "http://localhost:5173"
    # email (optional): invitations and notification emails are only sent when SMTP is configured
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True
    INVITE_TTL_DAYS: int = 7
    MAX_AVATAR_KB: int = 2048
    # durable jobs
    JOBS_INLINE: bool = False        # run jobs synchronously on enqueue (tests)
    EMBEDDED_WORKER: bool = True     # run the worker loop inside the API process (free-tier friendly)
    JOB_STALE_SECONDS: int = 900
    JOB_POLL_SECONDS: float = 2.0

    # processing limits
    CHUNK_CHARS: int = 1800
    CHUNK_OVERLAP: int = 200
    INTEL_MAX_CALLS_PER_DOC: int = 6
    INTEL_CHARS_PER_CALL: int = 7000
    RETRIEVAL_TOP_K: int = 14
    EXTERNAL_MIN_EVIDENCE_PER_STAGE: int = 2
    EXTERNAL_USER_AGENT: str = "NitiSphereIntelligence/2.1 (policy research tool; contact: set EXTERNAL_USER_AGENT to your email)"  # Wikimedia policy: identify yourself with real contact info

    @field_validator("DEV_AUTH_SECRET", mode="before")
    @classmethod
    def _blank_dev_secret(cls, v):
        # A blank value (e.g. an empty OS environment variable) must not crash dev login: fall back to the built-in
        # development secret. It is only ever used when AUTH_MODE=dev, which is refused in production.
        return v if v and str(v).strip() else "dev-only-secret-change-me-0123456789abcdef"

    @field_validator("ADMIN_EMAILS", "FRONTEND_ORIGINS", mode="before")
    @classmethod
    def _strip(cls, v):
        return (v or "").strip()

    @field_validator("FRONTEND_ORIGINS", "FRONTEND_BASE_URL", mode="after")
    @classmethod
    def _no_trailing_slash(cls, v):
        # A browser Origin header never has a trailing slash, so "https://app.vercel.app/" would never match in CORS.
        return ",".join(o.strip().rstrip("/") for o in v.split(",") if o.strip())

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalise_db_url(cls, v):
        # Supabase/Render show "postgresql://..." or "postgres://..."; SQLAlchemy needs an explicit driver.
        v = (v or "").strip()
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg2://" + v[len(prefix):]
        return v

    @property
    def admin_emails(self) -> List[str]:
        return [e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()]

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.FRONTEND_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def validate_production_settings(s: Settings) -> None:
    """Refuse to start in unsafe configurations."""
    if s.is_production:
        if s.AUTH_MODE == "dev":
            raise RuntimeError("AUTH_MODE=dev is not allowed when ENVIRONMENT=production")
        if s.DATABASE_URL.startswith("sqlite"):
            raise RuntimeError("SQLite is not allowed in production; use PostgreSQL (Supabase)")
        if s.AUTH_MODE == "supabase" and not (s.SUPABASE_JWT_SECRET or s.SUPABASE_URL):
            raise RuntimeError("Set SUPABASE_URL and/or SUPABASE_JWT_SECRET")
        if s.STORAGE_BACKEND == "supabase" and not (s.SUPABASE_URL and s.SUPABASE_SERVICE_ROLE_KEY):
            raise RuntimeError("STORAGE_BACKEND=supabase needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        origins = s.cors_origins
        if not origins or all("localhost" in o or "127.0.0.1" in o for o in origins):
            raise RuntimeError("FRONTEND_ORIGINS must contain your deployed frontend origin (e.g. https://your-app.vercel.app); "
                               "otherwise every browser request will be blocked by CORS")
        if "*" in origins:
            raise RuntimeError("FRONTEND_ORIGINS must list explicit origins, not '*'")


def production_warnings(s: Settings) -> list[str]:
    """Non-fatal production misconfigurations, logged at startup."""
    out: list[str] = []
    if not s.is_production:
        return out
    host = s.DATABASE_URL.split("@")[-1]
    if "db." in host and ".supabase.co" in host and "pooler" not in host:
        out.append("DATABASE_URL uses Supabase's direct host (IPv6 only); Render cannot reach it. Use the Session pooler URI (aws-0-<region>.pooler.supabase.com:5432).")
    if "localhost" in s.FRONTEND_BASE_URL:
        out.append("FRONTEND_BASE_URL points at localhost; links in emails will be wrong. Set it to your Vercel URL.")
    if not s.AI_MOCK_MODE and not (s.GEMINI_API_KEY or s.OPENROUTER_API_KEY):
        out.append("AI_MOCK_MODE=false but no GEMINI_API_KEY/OPENROUTER_API_KEY is set; AI stages will fail.")
    if not s.admin_emails:
        out.append("ADMIN_EMAILS is empty; nobody will get the Admin role.")
    return out


def env_override_warnings() -> list[str]:
    """Real process environment variables beat `.env` in pydantic-settings. Report any that silently differ from the .env file."""
    import os
    from pathlib import Path
    out: list[str] = []
    f = Path(".env")
    if not f.exists():
        return out
    try:
        from dotenv import dotenv_values
        file_vals = {k.upper(): v for k, v in dotenv_values(f).items() if v is not None}
    except Exception:
        return out
    for k, v in file_vals.items():
        if k in Settings.model_fields and k in os.environ and os.environ[k].strip() != str(v).strip():
            secret = any(t in k for t in ("KEY", "SECRET", "PASSWORD", "TOKEN", "URL"))
            out.append(f"{k}: a Windows/OS environment variable overrides the value in .env" + ("" if secret else f" (.env={v!r}, effective={os.environ[k]!r})"))
    return out
