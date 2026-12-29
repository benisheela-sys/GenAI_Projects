"""Order rules."""
import secrets
from datetime import time

import pytest
from conftest import DINNER, LUNCH, TOMORROW_LUNCH
from sqlalchemy import select

from app.models import Order
from app.rules import delivery, orders, setup
from app.rules.common import RuleError


@pytest.fixture
def place(s, people, shop):
    def go(customer="near", slot=LUNCH, handover="pickup", items=None, **extra):
        items = items or {shop.meals.id if slot != DINNER else shop.dosa.id: 2}
        extra = {"request_key": secrets.token_hex(16)} | extra
        return orders.place_order(s, people["counter"], getattr(shop, customer).id, slot_key=slot, items=items,
                                  handover=handover, **extra)
    return go


def refused(code, do, *args, **kwargs):
    with pytest.raises(RuleError) as e:
        do(*args, **kwargs)
    assert e.value.code == code


def test_cutoff_to_the_minute(place, clock):
    clock(10, 59)
    assert place().late_reason == ""
    clock(11, 0)
    refused("err_late", place)
    refused("err_late", place, late_reason="  ")
    assert place(late_reason="Regular customer").late_reason == "Regular customer"
    assert place(slot=TOMORROW_LUNCH, late_reason="ignored").late_reason == ""


def test_only_today_and_tomorrow(place):
    for slot in ("2027-01-04.2", "2027-01-07.2", "2027-13-01.2", "2027-01-05.99", "", "x"):
        refused("err_slot", place, slot=slot, late_reason="x")


def test_meal_that_is_switched_off(place, shop, s):
    setup.save_meal(s, 2, cutoff="11:00", active=False)
    refused("err_slot", place)


def test_numbers_start_again_each_day(place):
    assert [place().number, place(slot=DINNER).number, place(slot=TOMORROW_LUNCH).number, place().number] == [
        101, 102, 101, 103]


def test_same_request_makes_one_order(place, s):
    key = secrets.token_hex(16)
    assert place(request_key=key).id == place(request_key=key).id
    assert len(s.scalars(select(Order)).all()) == 1


def test_items_are_checked(place, shop, s):
    refused("err_items", place, items={shop.meals.id: 0})
    refused("err_qty", place, items={shop.meals.id: 101})
    refused("err_finished", place, items={shop.dosa.id: 1})  # dinner only
    refused("err_finished", place, items={99999: 1})
    setup.set_available(s, shop.meals.id, False)
    refused("err_finished", place)


def test_delivery_fee_address_and_waiting(place, shop):
    near = place(handover="delivery")
    assert (near.delivery_fee, near.total, near.address, near.waiting) == (20, 200, "1 Test Street", False)
    assert place().total == 180
    assert place("new", handover="delivery").waiting
    refused("err_address", place, "walk", handover="delivery")
    refused("err_handover", place, handover="drone")


def test_setting_the_band_releases_waiting_orders(place, shop, s, people, clock):
    order = place("new", handover="delivery")
    clock(11)
    refused("err_none_to_cook", orders.start_cooking, s, people["kitchen"], LUNCH)
    c = shop.new
    orders.save_customer(s, c.id, name=c.name, phone=c.phone, address=c.address, pay_type="advance",
                         band_id=str(shop.band.id))
    s.refresh(order)
    assert (order.waiting, order.delivery_fee) == (False, 20)
    assert orders.start_cooking(s, people["kitchen"], LUNCH) == 1


def test_later_price_changes_do_not_touch_old_orders(place, shop, s):
    order = place(handover="delivery")
    setup.save_item(s, shop.meals.id, name_en="Meals", name_ta="சாப்பாடு", price="120", meal_ids=[2])
    setup.save_band(s, shop.band.id, label="Near", up_to_km="2", fee="35")
    s.flush()
    s.refresh(order)
    assert order.total == 200 and order.items[0].name_en == "Full meals"
    assert place(handover="delivery").total == 275


def test_switched_off_customer(place, shop, s):
    shop.near.active = False
    s.flush()
    refused("err_customer_off", place)


def test_cooking_starts_for_one_meal_after_the_cutoff(place, s, people, clock):
    a, b, other = place(), place(), place(slot=DINNER)
    refused("err_not_closed", orders.start_cooking, s, people["kitchen"], LUNCH)
    clock(11)
    assert orders.start_cooking(s, people["kitchen"], LUNCH) == 2
    for o in (a, b, other):
        s.refresh(o)
    assert [a.status, b.status, other.status] == ["cooking", "cooking", "received"]
    refused("err_none_to_cook", orders.start_cooking, s, people["kitchen"], LUNCH)
    place(late_reason="late")
    assert orders.start_cooking(s, people["kitchen"], LUNCH) == 1


@pytest.mark.parametrize("handover, steps", [("pickup", ["ready", "picked_up"]),
                                             ("delivery", ["ready", "picked_up", "delivered"])])
def test_steps_double_tap_and_history(place, s, people, clock, handover, steps):
    order = place(handover=handover)
    refused("err_stale", orders.advance, s, people["counter"], order.id, seen="received")
    clock(11)
    orders.start_cooking(s, people["kitchen"], LUNCH)
    for step in steps:
        s.refresh(order)
        seen = order.status
        if seen == "ready" and handover == "delivery":
            refused("err_no_rider", orders.advance, s, people["counter"], order.id, seen=seen)
            delivery.assign(s, people["counter"], [order.id], to=f"staff:{people['rider'].id}")
        orders.advance(s, people["counter"], order.id, seen=seen, paid="cash")
        assert order.status == step
        refused("err_stale", orders.advance, s, people["counter"], order.id, seen=seen)
    refused("err_stale", orders.advance, s, people["counter"], order.id, seen=order.status)
    refused("err_cancel", orders.cancel_order, s, people["counter"], order.id, seen=order.status, charge="no")
    s.flush()
    s.refresh(order)
    assert [e.what for e in order.events] == ["received", "cooking", *steps]
    assert order.events[1].staff.role == "kitchen"


def test_cancel(place, s, people, clock):
    by = people["counter"]
    early, late, free = place(), place(), place()
    assert not orders.cancel_order(s, by, early.id, seen="received", charge="yes").charged  # free before the cut-off
    clock(11)
    refused("err_charge", orders.cancel_order, s, by, late.id, seen="received", charge="")
    assert orders.cancel_order(s, by, late.id, seen="received", charge="yes").charged
    assert not orders.cancel_order(s, by, free.id, seen="received", charge="no").charged
    refused("err_stale", orders.cancel_order, s, by, free.id, seen="received", charge="no")


def test_change(place, s, people, shop, clock):
    by, order = people["counter"], place()

    def change(items, handover="pickup", seen=None):
        s.flush()
        return orders.change_order(s, by, order.id, seen_items=seen or orders.fingerprint(order), items=items,
                                   handover=handover)
    before = orders.fingerprint(order)
    setup.save_item(s, shop.meals.id, name_en="Full meals", name_ta="x", price="120", meal_ids=[2])
    change({shop.meals.id: 3, shop.curd.id: 1}, "delivery")
    assert order.total == 3 * 90 + 50 + 20 and order.address == "1 Test Street"  # ordered items keep their price
    refused("err_stale", change, {shop.curd.id: 1}, seen=before)
    setup.set_available(s, shop.meals.id, False)
    change({shop.meals.id: 2})  # fewer of a finished item is fine, more is not
    refused("err_finished", change, {shop.meals.id: 5})
    refused("err_items", change, {})
    assert order.total == 180 and len(order.items) == 1
    clock(11)
    orders.start_cooking(s, by, LUNCH)
    s.refresh(order)
    refused("err_stale", change, {shop.meals.id: 1})


def test_customer_checks(s, shop):
    good = {"name": "A", "phone": "+91 90000 00009", "address": "", "pay_type": "handover", "band_id": ""}
    assert orders.save_customer(s, None, **good).phone == "9000000009"
    refused("err_phone_used", orders.save_customer, s, None, **good)
    for bad, code in (({"phone": "123"}, "err_phone"), ({"name": ""}, "err_name"), ({"pay_type": ""}, "err_pay_type"),
                      ({"band_id": "999"}, "err_missing"), ({"address": "x" * 201}, "err_address")):
        refused(code, orders.save_customer, s, None, **good | {"phone": "9000000010"} | bad)
    refused("err_band_in_use", setup.remove_band, s, shop.band.id)


def test_slots_follow_the_clock(s, clock):
    clock(15, 0)
    assert [x.closed for x in orders.slots(s)] == [True, True, True, False] + [False] * 4
    clock(23, 59)
    assert all(x.closed for x in orders.slots(s)[:4])
    assert orders.slots(s)[0].meal.cutoff == time(7)
