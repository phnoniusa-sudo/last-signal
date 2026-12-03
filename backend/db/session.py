"""Engine and session factory. DATABASE_URL selects Postgres or SQLite."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.models import Base


def make_engine(url: str, *, echo: bool = False) -> Engine:
    if not url:
        url = "sqlite://"
    kw: dict = {"echo": echo, "future": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
        if url in {"sqlite://", "sqlite:///:memory:"}:
            # One shared in-memory database across connections/sessions.
            kw["poolclass"] = StaticPool
    return create_engine(url, **kw)


def make_session_factory(url: str | None = None, *, create_all: bool | None = None, engine: Engine | None = None):
    """Return a sessionmaker. For SQLite without migrations, create_all defaults to True."""
    engine = engine or make_engine(url or "sqlite://")
    dialect = engine.dialect.name
    if create_all is None:
        create_all = dialect == "sqlite"
    if create_all:
        Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)


@contextmanager
def session_scope(factory) -> Iterator[Session]:
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
