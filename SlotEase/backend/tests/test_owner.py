from datetime import timedelta

from test_booking import TOMORROW, at, book


def test_login(client, make_owner):
    make_owner()
    ok = client.post("/auth/login", json={"email": "GLOW@example.com", "password": "secret-pass"})
    assert ok.status_code == 200
    bad = client.post("/auth/login", json={"email": "glow@example.com", "password": "nope"})
    assert bad.status_code == 401


def test_owner_routes_need_a_token(client):
    for method, path in [("get", f"/appointments?date={TOMORROW}"), ("get", "/services"),
                         ("get", "/stats"), ("patch", "/appointments/1"), ("get", "/me")]:
        r = client.request(method, path, json={"status": "completed"})
        assert r.status_code == 401, path
    assert client.get("/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_tenants_never_see_each_other(client, make_owner):
    glow, fit = make_owner(), make_owner("Fit Physio", "fit@example.com")
    assert book(client, glow, at(11)).status_code == 201
    assert book(client, fit, at(11)).status_code == 201  # same time, other business

    q = {"date": TOMORROW}
    mine = client.get("/appointments", params=q, headers=glow["headers"]).json()
    theirs = client.get("/appointments", params=q, headers=fit["headers"]).json()
    assert len(mine) == len(theirs) == 1 and mine[0]["id"] != theirs[0]["id"]

    h = fit["headers"]
    assert client.patch(f"/appointments/{mine[0]['id']}", json={"status": "cancelled"},
                        headers=h).status_code == 404
    service = {"name": "Hacked", "duration_min": 10, "price": 1}
    assert client.put(f"/services/{glow['service_id']}", json=service, headers=h).status_code == 404
    assert client.delete(f"/services/{glow['service_id']}", headers=h).status_code == 404
    # A service of one business cannot be booked through another one's page.
    assert book(client, {**fit, "service_id": glow["service_id"]}, at(14)).status_code == 404


def test_same_name_gets_a_different_link(client, make_owner):
    assert make_owner()["slug"] == "glow-salon"
    assert make_owner(email="two@example.com")["slug"] != "glow-salon"
    assert make_owner("Login", "three@example.com")["slug"] != "login"


def test_stats(client, make_owner):
    shop = make_owner()
    for hour in (10, 11, 12, 13):
        book(client, shop, at(hour))
    rows = client.get("/appointments", params={"date": TOMORROW}, headers=shop["headers"]).json()
    for row, status in zip(rows, ["completed", "no_show", "cancelled"]):
        client.patch(f"/appointments/{row['id']}", json={"status": status}, headers=shop["headers"])
    s = client.get("/stats", params={"month": f"{TOMORROW:%Y-%m}"}, headers=shop["headers"]).json()
    assert (s["bookings"], s["no_show_rate"], s["revenue_estimate"]) == (3, 50, 800)
    assert s["busiest_day"] == f"{TOMORROW:%A}"


def test_price_change_and_delete_keep_history(client, make_owner):
    shop = make_owner()
    book(client, shop, at(11))
    url, h = f"/services/{shop['service_id']}", shop["headers"]
    client.put(url, json={"name": "Premium cut", "duration_min": 45, "price": 999}, headers=h)
    assert client.delete(url, headers=h).status_code == 204
    assert client.get("/services", headers=h).json() == []
    row = client.get("/appointments", params={"date": TOMORROW}, headers=h).json()[0]
    assert row["price"] == 400


def test_week_view(client, make_owner):
    shop = make_owner()
    for d in (0, 3):
        book(client, shop, at(11, day=TOMORROW + timedelta(days=d)))
    r = client.get("/appointments", params={"date": TOMORROW, "days": 7}, headers=shop["headers"])
    assert len(r.json()) == 2
