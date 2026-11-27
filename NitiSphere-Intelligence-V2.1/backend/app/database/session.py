import time

from sqlalchemy import create_engine, event, exc
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


IDLE_PING_SECONDS = 30   # only verify a pooled connection if it has been idle this long


def _install_idle_ping(engine):
    """pool_pre_ping=True costs one extra round trip to the (remote) database on EVERY request. Poolers such as Supabase's
    close idle connections, so instead we only ping connections that have been idle for a while."""
    @event.listens_for(engine, "checkout")
    def _checkout(dbapi_conn, record, proxy):
        now = time.monotonic()
        last = record.info.get("last_used")
        if last is not None and now - last > IDLE_PING_SECONDS:
            try:
                cur = dbapi_conn.cursor(); cur.execute("SELECT 1"); cur.close()
            except Exception as e:  # stale connection: make SQLAlchemy discard it and open a fresh one
                raise exc.DisconnectionError() from e
        record.info["last_used"] = now

    @event.listens_for(engine, "checkin")
    def _checkin(dbapi_conn, record):
        record.info["last_used"] = time.monotonic()


def _make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    # Small pool: Supabase's pooler has a connection cap and a free Render instance has one process.
    e = create_engine(url, pool_size=5, max_overflow=5, pool_timeout=20, pool_recycle=240, pool_pre_ping=False,
                      connect_args={"connect_timeout": 10, "keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3})
    _install_idle_ping(e)
    return e


engine = _make_engine(get_settings().DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
