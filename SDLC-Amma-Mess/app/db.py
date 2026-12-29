from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from . import config

IST = timezone(timedelta(hours=5, minutes=30))
engine = create_engine(config.database_url(), pool_pre_ping=True)
Session = sessionmaker(engine)


def now():
    return datetime.now(IST).replace(microsecond=0)


def get_session():
    """One database session per request. Routes commit; anything uncommitted is undone."""
    with Session() as session:
        yield session
