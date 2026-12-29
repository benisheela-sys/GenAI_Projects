import re
import time

import pytest
from conftest import PASSWORD
from fastapi.routing import APIRoute

from app import auth, main

OPEN = {("GET", "/login"), ("POST", "/login"), ("POST", "/logout"),
        ("GET", "/r/{token}"), ("POST", "/r/{token}/orders/{order_id}")}  # private links, tested in test_delivery.py
ANY_STAFF = {("GET", "/"), ("GET", "/help"), ("GET", "/password"), ("POST", "/password")}


def routes():
    found = set()

    def walk(items):
        for r in items:
            if isinstance(r, APIRoute):
                found.update((m, r.path) for m in r.methods)
            elif hasattr(r, "effective_route_contexts"):
                for c in r.effective_route_contexts():
                    found.update((m, c.path) for m in c.methods)
    walk(main.app.routes)
    return found


def url(path):
    return re.sub(r"\{.*?\}", "1", path)


def test_route_list_is_complete():
    assert ("POST", "/owner/staff/{staff_id}") in routes() and ("POST", "/kitchen/start") in routes() and len(routes()) >= 35


def test_every_other_page_needs_sign_in(client):
    for method, path in routes() - OPEN:
        r = client.request(method, url(path))
        assert (r.status_code, r.headers.get("location")) == (303, "/login"), (method, path)


@pytest.mark.parametrize("role", ["owner", "counter", "kitchen", "rider"])
def test_each_role_opens_only_its_own_pages(as_role, role):
    c = as_role(role)
    assert c.get("/").status_code in (200, 303) and c.get("/password").status_code == 200
    for method, path in routes() - OPEN - ANY_STAFF:
        mine = role == "owner" or path.startswith(f"/{role}")
        status = c.request(method, url(path)).status_code
        assert (status != 403) if mine else (status == 403), (method, path, status)


def test_wrong_password_and_unknown_login_look_the_same(client, people):
    a = client.post("/login", data={"login": "owner", "password": "nope"})
    b = client.post("/login", data={"login": "nobody", "password": "nope"})
    assert a.status_code == b.status_code == 403
    assert "Wrong login or password" in a.text and "Wrong login or password" in b.text


def test_lock_after_five_wrong_tries_only_for_that_login(client, people):
    for _ in range(5):
        assert client.post("/login", data={"login": "owner", "password": "x"}).status_code == 403
    assert client.post("/login", data={"login": "owner", "password": PASSWORD}).status_code == 429
    assert client.post("/login", data={"login": "counter", "password": PASSWORD}).status_code == 303


def test_lock_ends_after_five_minutes(client, people, monkeypatch):
    for _ in range(5):
        client.post("/login", data={"login": "owner", "password": "x"})
    later = time.time() + 301
    monkeypatch.setattr(auth.time, "time", lambda: later)
    assert client.post("/login", data={"login": "owner", "password": PASSWORD}).status_code == 303


def test_changed_or_expired_cookie_is_refused(as_role, monkeypatch):
    c = as_role("counter")
    good = c.cookies["staff"]
    person, expires, signature = good.split(".")
    for bad in (f"{int(person) - 1}.{expires}.{signature}", f"{person}.{int(expires) + 9}.{signature}", "x", "1.2.3"):
        c.cookies.clear()
        assert c.get("/password", headers={"cookie": f"staff={bad}"}).status_code == 303
    assert c.get("/password", headers={"cookie": f"staff={good}"}).status_code == 200
    later = time.time() + auth.SESSION_SECONDS + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)
    assert c.get("/password", headers={"cookie": f"staff={good}"}).status_code == 303


def test_sign_out(as_role):
    c = as_role("owner")
    c.post("/logout")
    assert c.get("/").status_code == 303


def test_own_password_change_signs_out_other_devices(as_role):
    c = as_role("rider")
    old = c.cookies["staff"]
    assert c.post("/password", data={"old": "wrong", "new": "another-one"}).status_code == 400
    assert c.post("/password", data={"old": PASSWORD, "new": "short"}).status_code == 400
    assert c.post("/password", data={"old": PASSWORD, "new": "another-one"}).status_code == 303
    assert c.get("/password").status_code == 200
    c.cookies.clear()
    assert c.get("/password", headers={"cookie": f"staff={old}"}).status_code == 303


def test_password_is_not_stored_as_text(people):
    assert PASSWORD not in people["owner"].password_hash


def test_private_headers(client):
    r = client.get("/login")
    assert r.headers["cache-control"] == "no-store" and r.headers["x-frame-options"] == "DENY"
    assert client.get("/nothing").status_code == 404
