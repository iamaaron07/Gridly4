from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal = None


def get_engine(url: str | None = None):
    global _engine, _SessionLocal
    if url is not None:
        engine = create_engine(url, pool_pre_ping=True, future=True)
        _engine = engine
        _SessionLocal = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)
        return engine
    if _engine is None:
        get_engine(get_settings().database_url)
    return _engine


def SessionLocal() -> Session:  # noqa: N802 - factory name kept conventional
    if _SessionLocal is None:
        get_engine()
    return _SessionLocal()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
