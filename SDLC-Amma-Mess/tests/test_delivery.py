"""Riders, private links and cash checks."""
import logging
import re
import secrets
from datetime import date

import pytest
from conftest import HASH, LUNCH
from sqlalchemy import select

from app import main
from app.models import CashCheck, Entry, Order, Run, Staff
from app.rules import delivery, ledger, orders
from app.rules.common import RuleError


def refused(code, do, *args, **kwargs):
    with pytest.raises(RuleError) as e:
        do(*args, **kwargs)
    assert e.value.code == code


@pytest.fixture
def d(s, people, shop, clock):
    """Three ready deliveries for Mani (₹110 each) and one for pickup, all at 11 AM."""
    class D:
        by, rider = people["counter"], people["rider"]

        def assign(self, *found, to=None, **extra):
            return delivery.assign(s, self.by, [o.id for o in found], to=to or f"staff:{self.rider.id}", **extra)

        def deliver(self, o, paid="cash", **who):
            who = who or {"rider": self.rider}
            for seen in ("ready", "picked_up"):
                if o.status == seen:
                    delivery.rider_step(s, o.id, seen=seen, paid=paid, **who)

    def place(handover):
        return orders.place_order(s, None, shop.near.id, slot_key=LUNCH, items={shop.meals.id: 1}, handover=handover,
                                  request_key=secrets.token_hex(16))
    d = D()
    d.other = Staff(name="Second Rider", login="rider2", password_hash=HASH, role="rider")
    s.add(d.other)
    d.a, d.b, d.c, d.pickup = [place(h) for h in ("delivery", "delivery", "delivery", "pickup")]
    refused("err_assigned", d.assign, d.a)  # not cooking yet
    clock(11)
    orders.start_cooking(s, None, LUNCH)
    for o in (d.a, d.b, d.c, d.pickup):
        s.refresh(o)
        orders.advance(s, None, o.id, seen="cooking")
    s.commit()
    return d


def test_only_the_right_orders_can_be_given_out(d, s, people):
    refused("err_no_orders", d.assign)
    refused("err_assigned", d.assign, d.a, d.pickup)
    assert d.a.run_id is None
    for to in ("none", "staff:x", "staff:99999", f"staff:{people['kitchen'].id}", "round:99999", "boss"):
        refused("err_missing" if to == "round:99999" else "err_rider", d.assign, d.a, to=to)
    refused("err_outside", d.assign, d.a, to="outside", outside_name=" ")
    d.assign(d.a)
    refused("err_assigned", d.assign, d.a, to=f"staff:{d.other.id}")


def test_take_back_until_the_rider_has_it(d, s):
    d.assign(d.a, d.b)
    delivery.unassign(s, d.a.id)
    d.assign(d.a, to=f"staff:{d.other.id}")
    delivery.rider_step(s, d.b.id, seen="ready", paid="", rider=d.rider)
    refused("err_with_rider", delivery.unassign, s, d.b.id)
    refused("err_with_rider", delivery.unassign, s, d.c.id)  # never given out


def test_rider_moves_only_their_own_orders(d, s):
    d.assign(d.a)
    s.commit()
    for bad in ({"rider": d.other}, {"run": d.assign(d.b, to="outside", outside_name="Temp")}):
        with s.begin_nested() as undo:
            refused("err_not_yours", delivery.rider_step, s, d.a.id, seen="ready", paid="", **bad)
            undo.rollback()
    assert d.a.status == "ready"
    refused("err_stale", delivery.rider_step, s, d.a.id, seen="cooking", paid="", rider=d.rider)
    delivery.rider_step(s, d.a.id, seen="ready", paid="", rider=d.rider)
    refused("err_stale", delivery.rider_step, s, d.a.id, seen="ready", paid="", rider=d.rider)
    refused("err_paid", delivery.rider_step, s, d.a.id, seen="picked_up", paid="", rider=d.rider)


def test_cash_check(d, s, people):
    first, second = d.assign(d.a, d.b), d.assign(d.c)
    d.deliver(d.a, "cash")
    assert delivery.cash_waiting(s) == [["Rider", [], 0, 1]]  # one order of this round is still out
    d.deliver(d.b, "upi")
    d.deliver(d.c, "cash")
    assert delivery.cash_waiting(s) == [["Rider", [first.id, second.id], 220, 0]]
    ids = [first.id, second.id]

    def check(run_ids=ids, expected="220", counted="220", note=""):
        return delivery.check_cash(s, d.by, run_ids, expected=expected, counted=counted, note=note)
    refused("err_cash_stale", check, expected="110")
    refused("err_cash_stale", check, run_ids=[])
    refused("err_counted", check, counted="")
    refused("err_cash_note", check, counted="200")
    assert check(counted="200", note="Lost a note").counted == 200
    refused("err_cash_stale", check)
    assert delivery.cash_waiting(s) == []


def test_two_riders_cannot_be_checked_together(d, s):
    one, two = d.assign(d.a), d.assign(d.b, to=f"staff:{d.other.id}")
    d.deliver(d.a)
    d.deliver(d.b, rider=d.other)
    refused("err_cash_stale", delivery.check_cash, s, d.by, [one.id, two.id], expected="220", counted="220", note="")


def test_undone_payment_leaves_the_cash_check(d, s, people):
    d.assign(d.a)
    d.deliver(d.a)
    paid = s.scalars(select(Entry).where(Entry.order_id == d.a.id, Entry.kind == "payment")).one()
    ledger.reverse(s, people["owner"], paid.id, note="Was not paid")
    assert delivery.cash_waiting(s) == []


# ---------- Pages ----------

def test_counter_gives_orders_to_a_rider_who_delivers(as_role, d, s):
    c = as_role("counter")
    text = c.get("/counter/deliveries").text
    assert "No rider yet: 3" in text and "1 Test Street" in text
    assert "Choose a rider" in c.get(f"/counter/orders/{d.a.id}").text
    r = c.post("/counter/deliveries", data={"order": [d.a.id, d.b.id]})
    assert r.status_code == 400 and r.text.count("checked>") >= 2
    assert c.post("/counter/deliveries", data={"order": [d.a.id, d.b.id], "to": f"staff:{d.rider.id}"}).status_code == 303
    assert "Rider: Rider" in c.get(f"/counter/orders/{d.a.id}").text
    assert c.post(f"/counter/deliveries/orders/{d.b.id}/remove").status_code == 303
    r = as_role("rider")
    assert r.get("/").headers["location"] == "/rider"
    text = r.get("/rider").text
    for shown in ("Mani Sample", "tel:+919000000001", "1 Test Street", "Collect ₹110", ">101<"):
        assert shown in text
    assert ">102<" not in text and ">103<" not in text
    step = f"/rider/orders/{d.a.id}"
    assert r.post(step, data={"seen": "ready"}).status_code == 303
    assert "Choose how they paid" in r.post(step, data={"seen": "picked_up"}).text
    assert r.post(step, data={"seen": "picked_up", "paid": "cash"}).status_code == 303
    text = r.get("/rider").text
    assert "Cash to hand over: <b>₹110" in text and "Mani Sample" not in text and "1 Test Street" not in text
    assert r.post(f"/rider/orders/{d.b.id}", data={"seen": "ready"}).status_code == 400
    s.expire_all()
    assert d.b.status == "ready"
    c = as_role("counter")
    run = s.scalars(select(Run.id)).first()
    form = {"run": [run], "expected": "110", "counted": "100"}
    r = c.post("/counter/cash", data=form)
    assert r.status_code == 400 and 'value="100"' in r.text
    assert c.post("/counter/cash", data=form | {"note": "Short"}).status_code == 303
    text = c.get("/counter/cash").text
    assert "₹10 missing" in text and "No rider has cash" in text
    assert s.scalars(select(CashCheck)).one().staff_id == d.by.id


def test_advance_order_shows_nothing_to_collect(as_role, d, s, shop):
    c = shop.new
    orders.save_customer(s, c.id, name=c.name, phone=c.phone, address=c.address, pay_type="advance",
                         band_id=str(shop.band.id))
    o = orders.place_order(s, None, c.id, slot_key=LUNCH, items={shop.meals.id: 1}, handover="delivery",
                           request_key=secrets.token_hex(16), late_reason="x")
    orders.start_cooking(s, None, LUNCH)
    s.refresh(o)
    d.assign(o)
    s.commit()
    text = as_role("rider").get("/rider").text
    assert "Nothing to collect" in text and "4,8" not in text and "alance" not in text and "Still cooking: 1" in text


@pytest.fixture
def link(as_role, d, s):
    c = as_role("counter")
    data = {"order": [d.a.id], "to": "outside", "outside_name": "Temp Rider"}
    assert c.post("/counter/deliveries", data=data).status_code == 303
    path = re.search(r'value="http://testserver(/r/[\w-]+)"', c.get("/counter/deliveries").text)[1]
    c.cookies.clear()
    return path


def test_outside_rider_link(client, link, d, s):
    assert len(link) > 40
    text = client.get(link).text
    assert "Temp Rider" in text and "Mani Sample" in text and ">102<" not in text
    assert client.post(f"{link}/orders/{d.b.id}", data={"seen": "ready"}).status_code == 400
    assert client.post(f"{link}/orders/{d.a.id}", data={"seen": "ready"}).status_code == 303
    assert client.post(f"{link}/orders/{d.a.id}", data={"seen": "picked_up", "paid": "cash"}).status_code == 303
    text = client.get(link).text
    assert "₹110" in text and "Mani Sample" not in text
    s.expire_all()
    line = s.scalars(select(Entry).where(Entry.kind == "payment")).one()
    assert line.staff_id is None and line.note == "Outside rider Temp Rider"
    assert client.get("/counter/deliveries").status_code == 303  # the link opens nothing else


def test_link_ends_the_same_day(client, link, d, clock):
    clock(23, 59)
    assert client.get(link).status_code == 200
    clock(0, 0, day=6)
    wrong = client.get("/r/" + "x" * 43)
    old = client.get(link)
    assert old.status_code == wrong.status_code == 404 and old.text == wrong.text
    assert client.post(f"{link}/orders/{d.a.id}", data={"seen": "ready"}).status_code == 404


def test_link_can_be_stopped_or_given_more_orders(as_role, link, d, s):
    c = as_role("counter")
    run = s.scalars(select(Run)).one()
    assert run.day == date(2027, 1, 5)
    c.post("/counter/deliveries", data={"order": [d.b.id], "to": f"round:{run.id}"})
    assert ">102<" in c.get(link).text
    assert c.post(f"/counter/deliveries/rounds/{run.id}/stop").status_code == 303
    assert c.get(link).status_code == 404
    refused("err_rider", d.assign, d.c, to=f"round:{run.id}")
    assert c.post(f"/counter/deliveries/orders/{d.a.id}/remove").status_code == 303


def test_rider_is_told_about_a_cancelled_order(as_role, d, s):
    d.assign(d.a)
    orders.cancel_order(s, d.by, d.a.id, seen="ready", charge="no")
    s.commit()
    text = as_role("rider").get("/rider").text
    assert "Order 101 was cancelled" in text and "Mani Sample" not in text


def test_log_hides_links_and_phone_numbers():
    def logged(path):
        record = logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d',
                                   ("127.0.0.1:1", "GET", path, "1.1", 200), None)
        for f in logging.getLogger("uvicorn.access").filters:
            f.filter(record)
        return record.getMessage()
    assert main.PrivateLog
    assert "secret" not in logged("/r/secret/orders/5") and "/orders/5" in logged("/r/secret/orders/5")
    assert "secret" not in logged("/r/secret?x=1")
    assert "9000000001" not in logged("/counter/new?phone=9000000001")
