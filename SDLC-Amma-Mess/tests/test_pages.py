"""Counter and kitchen pages."""
import re

import pytest
from conftest import LUNCH
from sqlalchemy import select

from app.models import Customer, Order


@pytest.fixture
def counter(as_role, shop):
    return as_role("counter")


def key(client, phone="9000000001", slot=LUNCH):
    return re.search(r'name="request_key" value="(\w+)"', client.get(f"/counter/new?phone={phone}&slot={slot}").text)[1]


def add(client, shop, phone="9000000001", **data):
    data = {"phone": phone, "slot": LUNCH, "handover": "pickup", f"q_{shop.meals.id}": "2"} | data
    return client.post("/counter/new", data={"request_key": key(client, phone, data["slot"])} | data)


def latest(s):
    s.expire_all()
    return s.scalars(select(Order).order_by(Order.id.desc())).first()


def test_order_from_phone_number_to_pickup(counter, shop, s, clock):
    r = counter.get(f"/counter/new?phone=90000 00001&slot={LUNCH}")
    assert "Mani Sample" in r.text and "Full meals" in r.text and "Dosa" not in r.text
    assert add(counter, shop).status_code == 303
    o = latest(s)
    page = f"/counter/orders/{o.id}"
    assert "₹180" in counter.get(page).text and "Orders close at 11:00 AM" in counter.get(page).text
    assert counter.get("/counter/find?number=101").headers["location"] == page
    clock(11)
    assert "Moves 1 new order to Cooking" in counter.get(page).text
    assert counter.post("/counter/start", data={"slot": LUNCH}).status_code == 303
    for seen, label in (("cooking", "Mark ready"), ("ready", "Mark picked up")):
        in_list = "Take ₹180 and hand over" if seen == "ready" else label
        assert label in counter.get(page).text and in_list in counter.get("/counter").text
        if seen == "ready":
            assert "Choose how they paid" in counter.post(page + "/next", data={"seen": seen}).text
        assert counter.post(page + "/next", data={"seen": seen, "paid": "upi"}).status_code == 303
        assert "already updated" in counter.post(page + "/next", data={"seen": seen}).text
    assert "Finished." in counter.get(page).text and "Paid by UPI" in counter.get(page).text
    assert "Finished and cancelled: 1" in counter.get("/counter").text


def test_new_customer_and_first_delivery_waits(counter, shop, s):
    assert "New customer" in counter.get(f"/counter/new?phone=9000000055&slot={LUNCH}").text
    r = add(counter, shop, "9000000055", name="Latha Sample", pay_type="handover", address="9 Test Road",
            handover="delivery")
    assert r.status_code == 303
    o, c = latest(s), s.scalar(select(Customer).where(Customer.phone == "9000000055"))
    assert o.waiting and "waits until" in counter.get(f"/counter/orders/{o.id}").text
    assert "Waiting for a distance band: 1" in counter.get("/counter").text
    assert "waits for the distance band" in counter.get(f"/counter/customers/{c.id}").text
    counter.post(f"/counter/customers/{c.id}", data={"name": c.name, "phone": c.phone, "address": c.address,
                                                     "pay_type": "handover", "band": shop.band.id, "active": "1"})
    assert not latest(s).waiting and "₹200" in counter.get(f"/counter/orders/{o.id}").text


def test_refused_order_saves_nothing_and_keeps_the_form(counter, shop, s):
    r = add(counter, shop, "9000000056", name="Latha Sample", pay_type="advance", handover="delivery")
    assert r.status_code == 400 and "Enter the delivery address" in r.text
    assert 'value="Latha Sample"' in r.text and 'max="100" inputmode="numeric" value="2"' in r.text
    assert 'value="advance" required checked' in r.text and 'value="delivery" checked' in r.text
    assert not s.scalar(select(Customer).where(Customer.phone == "9000000056")) and latest(s) is None
    assert "whole number" in add(counter, shop, **{f"q_{shop.meals.id}": "1.5"}).text


def test_address_added_for_a_customer_without_one(counter, shop, s):
    assert add(counter, shop, "9000000003", handover="delivery", address="3 Test Street").status_code == 303
    assert latest(s).address == "3 Test Street" and latest(s).customer.address == "3 Test Street"


def test_late_order_needs_a_reason(counter, shop, s, clock):
    clock(11, 5)
    assert "closed, needs a reason" in counter.get("/counter/new").text
    assert "Enter a reason" in add(counter, shop).text
    assert add(counter, shop, late_reason="Called late").status_code == 303
    assert "Late order: Called late" in counter.get(f"/counter/orders/{latest(s).id}").text


def test_change_and_cancel_pages(counter, shop, s, clock):
    add(counter, shop)
    page = f"/counter/orders/{latest(s).id}"
    seen = re.search(r'name="seen_items" value="(.*?)"', counter.get(page + "/change").text)[1]
    data = {"seen_items": seen, "handover": "delivery", f"q_{shop.meals.id}": "1", f"q_{shop.curd.id}": "1"}
    assert counter.post(page + "/change", data=data).status_code == 303
    assert "₹160" in counter.get(page).text
    assert "already updated" in counter.post(page + "/change", data=data).text
    clock(11)
    assert "Choose whether" in counter.post(page + "/cancel", data={"seen": "received"}).text
    assert counter.post(page + "/cancel", data={"seen": "received", "charge": "yes"}).status_code == 303
    assert "was charged ₹160" in counter.get(page).text


def test_not_found_and_empty_search(counter):
    r = counter.get("/counter/find?number=9999")
    assert r.status_code == 404 and "There is no order 9999 today" in r.text and 'value="9999"' in r.text
    assert "Type the order number" in counter.get("/counter/find?number=").text
    assert counter.get("/counter/find?number=%3Cb%3E").status_code == 404
    assert counter.get("/counter/orders/99999").status_code == 404


def test_unfinished_orders_from_yesterday_stay_visible(counter, shop, clock):
    add(counter, shop)
    clock(8, day=6)
    assert "5 Jan" in counter.get("/counter").text


def test_customer_search(counter):
    assert "Devi Sample" in counter.get("/counter/customers?q=devi").text
    assert "Devi Sample" in counter.get("/counter/customers?q=90000 00002").text
    assert "No customer matches" in counter.get("/counter/customers?q=%25").text
    assert counter.post("/counter/customers/new", data={"name": "Z", "phone": "9000000001", "pay_type": "handover"}
                        ).status_code == 400


def test_kitchen_totals_and_packing(as_role, shop, s, clock):
    c = as_role("counter")
    add(c, shop, **{f"q_{shop.curd.id}": "1"})
    add(c, shop, handover="delivery", **{f"q_{shop.meals.id}": "3"})
    add(c, shop, "9000000002", handover="delivery", pay="advance")  # waits for a band, so it is not counted
    k = as_role("kitchen")
    early = k.get(f"/kitchen?slot={LUNCH}").text
    assert re.findall(r'class="qty">(\d+)', early) == ["5", "1"] and "can still change" in early
    assert "1 more waiting" in early and "Start cooking" not in early
    clock(11)
    assert "Moves 2 new orders" in k.get("/kitchen").text  # the meal that just closed opens by itself
    k.post("/kitchen/start", data={"slot": LUNCH})
    text = k.get("/kitchen").text
    assert "To pack: 2" in text and ">101<" in text and ">102<" in text
    first = s.scalars(select(Order).order_by(Order.id)).first()
    assert k.post(f"/kitchen/orders/{first.id}/ready", data={"slot": LUNCH}).status_code == 303
    assert k.post(f"/kitchen/orders/{first.id}/ready", data={"slot": LUNCH}).status_code == 400
    assert "To pack: 1" in k.get("/kitchen").text


def test_kitchen_never_gets_names_phones_addresses_or_money(as_role, shop, clock):
    add(as_role("counter"), shop, handover="delivery")
    clock(11)
    k = as_role("kitchen")
    before = k.get("/kitchen").text
    k.post("/kitchen/start", data={"slot": LUNCH})
    for text in (before, k.get("/kitchen").text, k.post("/kitchen/start", data={"slot": LUNCH}).text):
        for private in ("Sample", "900000", "Test Street", "₹"):
            assert private not in text
    assert k.get("/").headers["location"] == "/kitchen"
