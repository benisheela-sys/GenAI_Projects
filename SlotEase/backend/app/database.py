from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

# prepare_threshold=None keeps us compatible with the connection poolers used by Supabase and Neon.
engine = create_engine(
    settings.database_url, pool_pre_ping=True, connect_args={"prepare_threshold": None}
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as db:
        yield db


def create_tables():
    from . import models  # noqa: F401  (registers the tables)

    with engine.begin() as conn:
        # Needed by the "no overlapping appointments" rule in models.py
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.create_all(engine)
