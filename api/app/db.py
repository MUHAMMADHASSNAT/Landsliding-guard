"""Database engine and session.

PostgreSQL + PostGIS (Docker) is the deployment target. On a PC without Docker the
same models run on SQLite. Geometry is stored as GeoJSON text in both; on PostGIS,
the API applies db/postgis_geom.sql at startup (after the tables exist): geometry
columns + GIST indexes kept in sync by triggers, so spatial SQL is available there.
"""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .settings import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    kw: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    eng = create_engine(url, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _fk(dbapi_conn, _):  # noqa: ANN001
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return eng


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
