import pytest

from app.core.config import Settings, production_warnings, validate_production_settings

BASE = dict(ENVIRONMENT="production", AUTH_MODE="supabase", SUPABASE_URL="https://x.supabase.co", SUPABASE_SERVICE_ROLE_KEY="k",
            STORAGE_BACKEND="supabase", DATABASE_URL="postgresql://u:p@aws-0-eu.pooler.supabase.com:5432/postgres",
            FRONTEND_ORIGINS="https://app.vercel.app/", FRONTEND_BASE_URL="https://app.vercel.app/")


def mk(**kw):
    return Settings(_env_file=None, **{**BASE, **kw})


def test_valid_production_config_and_normalisation():
    s = mk()
    validate_production_settings(s)
    assert s.DATABASE_URL.startswith("postgresql+psycopg2://")
    assert s.cors_origins == ["https://app.vercel.app"]          # trailing slash removed
    assert s.FRONTEND_BASE_URL == "https://app.vercel.app"


def test_postgres_scheme_is_normalised():
    assert mk(DATABASE_URL="postgres://u:p@h/db").DATABASE_URL == "postgresql+psycopg2://u:p@h/db"


@pytest.mark.parametrize("kw", [
    dict(AUTH_MODE="dev"), dict(DATABASE_URL="sqlite:///x.db"), dict(FRONTEND_ORIGINS="http://localhost:5173"),
    dict(FRONTEND_ORIGINS="*"), dict(SUPABASE_SERVICE_ROLE_KEY=""),
])
def test_unsafe_production_configs_are_refused(kw):
    with pytest.raises(RuntimeError):
        validate_production_settings(mk(**kw))


def test_direct_host_warning():
    w = production_warnings(mk(DATABASE_URL="postgresql://u:p@db.abc.supabase.co:5432/postgres"))
    assert any("pooler" in x.lower() for x in w)
