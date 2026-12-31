"""Tests need a real PostgreSQL, because the double-booking rules live in the database.

They use their own database, so your development data is safe.
"""
import os

import psycopg
import pytest

TEST_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://slotease:slotease@localhost:5432/slotease_test")
if not TEST_URL.split("?")[0].endswith("_test"):
    raise RuntimeError("The test database name must end in _test, because tests wipe it.")
os.environ.update(DATABASE_URL=TEST_URL, JWT_SECRET="x" * 40, RESEND_API_KEY="", SMTP_HOST="")

server, name = TEST_URL.rsplit("/", 1)
with psycopg.connect(f"{server}/postgres", autocommit=True) as conn:
    if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone():
        conn.execute(f'CREATE DATABASE "{name}"')

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, create_tables, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    create_tables()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_owner(client):
    def make(name="Glow Salon", email="glow@example.com", duration=45):
        r = client.post("/auth/register", json={
            "business_name": name, "phone": "98765 43210", "email": email,
            "password": "secret-pass"})
        assert r.status_code == 201, r.text
        body = r.json()
        headers = {"Authorization": f"Bearer {body['token']}"}
        every_day = [{"weekday": d, "open_time": "10:00", "close_time": "19:00"} for d in range(7)]
        assert client.put("/working-hours", json=every_day, headers=headers).status_code == 200
        s = client.post("/services", headers=headers, json={
            "name": "Haircut + Beard", "duration_min": duration, "price": 400}).json()
        return {"slug": body["business"]["slug"], "headers": headers, "service_id": s["id"]}
    return make
