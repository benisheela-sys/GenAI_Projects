"""Tests use their own temporary database on the same PostgreSQL server, never the real one."""
import os
from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, make_url, text

from app import config

REAL = make_url(config.database_url())
TEST = REAL.set(database=f"amma_test_{os.getpid()}")  # one per run, so runs can go side by side
os.environ["DATABASE_URL"] = TEST.render_as_string(hide_password=False)
os.environ["SECRET_KEY"] = "test-key-" * 5

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import auth, db, main  # noqa: E402
from app.models import ROLES, Customer, Entry, FeeBand, Meal, MenuItem, Staff  # noqa: E402

PASSWORD = "good-password"
HASH = auth.hash_password(PASSWORD)  # once, because hashing is slow on purpose


@pytest.fixture(scope="session")
def database():
    admin = create_engine(REAL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{TEST.database}"'))
    try:
        command.upgrade(Config(config.ROOT / "alembic.ini"), "head")
        yield db.engine
    finally:
        db.engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE "{TEST.database}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def connection(database):
    """Everything a test does is undone afterwards."""
    with database.connect() as c:
        outer = c.begin()
        yield c
        outer.rollback()


@pytest.fixture
def s(connection):
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        yield session


@pytest.fixture
def client(connection):
    def session():
        with Session(connection, join_transaction_mode="create_savepoint") as one:
            yield one

    auth._wrong.clear()
    main.app.dependency_overrides[db.get_session] = session
    with TestClient(main.app, follow_redirects=False) as c:
        yield c
    main.app.dependency_overrides.clear()


@pytest.fixture
def people(s):
    """One person for each role; the login is the role name."""
    made = {r: Staff(name=r.title(), login=r, password_hash=HASH, role=r) for r in ROLES}
    s.add_all(made.values())
    s.commit()
    return made


@pytest.fixture
def as_role(client, people):
    def sign_in(role):
        client.cookies.clear()
        assert client.post("/login", data={"login": role, "password": PASSWORD}).status_code == 303
        return client
    return sign_in


@pytest.fixture
def clock(monkeypatch):
    """clock(9) makes it 9 AM on 5 January 2027. clock(19, 30, day=6) also works."""
    def set_to(hour, minute=0, day=5):
        monkeypatch.setattr(db, "now", lambda: datetime(2027, 1, day, hour, minute, tzinfo=db.IST))
    set_to(9)
    return set_to


LUNCH, DINNER, TOMORROW_LUNCH = "2027-01-05.2", "2027-01-05.4", "2027-01-06.2"


def add_shop(s):
    """A small menu, one fee band and three customers. All made up."""
    lunch, dinner = s.get(Meal, 2), s.get(Meal, 4)
    band = FeeBand(label="Near", up_to_km=2, fee=20)
    shop = SimpleNamespace(
        meals=MenuItem(name_en="Full meals", name_ta="முழு சாப்பாடு", price=90, meals=[lunch]),
        curd=MenuItem(name_en="Curd rice", name_ta="தயிர் சாதம்", price=50, meals=[lunch, dinner]),
        dosa=MenuItem(name_en="Dosa", name_ta="தோசை", price=60, meals=[dinner]), band=band,
        near=Customer(name="Mani Sample", phone="9000000001", address="1 Test Street", pay_type="handover", band=band),
        new=Customer(name="Devi Sample", phone="9000000002", address="2 Test Street", pay_type="advance"),
        walk=Customer(name="Kumar Sample", phone="9000000003", pay_type="handover"))
    s.add_all(vars(shop).values())
    s.flush()
    s.add(Entry(customer_id=shop.new.id, kind="topup", amount=5000, method="cash", at=db.now()))
    s.commit()
    return shop


@pytest.fixture
def shop(s, clock):
    return add_shop(s)
