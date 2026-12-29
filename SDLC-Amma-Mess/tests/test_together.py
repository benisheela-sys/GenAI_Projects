"""Real simultaneous requests, saved for real in the temporary test database."""
import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import LUNCH, add_shop
from sqlalchemy import select, text

from app import db
from app.models import Customer, Order
from app.rules import delivery, ledger, orders
from app.rules.common import RuleError


@pytest.fixture
def ids(database, clock):
    with db.Session() as s:
        shop = add_shop(s)
        yield {"near": shop.near.id, "new": shop.new.id, "item": shop.meals.id, "band": shop.band.id}
    with db.engine.begin() as c:
        c.execute(text("TRUNCATE ledger, order_events, order_items, orders, delivery_runs, cash_checks, customers, fee_bands, menu_item_meals, menu_items"))


def together(jobs):
    def run(job):
        with db.Session() as s:
            try:
                result = job(s)
                s.commit()
                return getattr(result, "id", result)
            except RuleError as e:
                return e.code
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(run, jobs))


def place(ids, key=None, who="near", handover="pickup"):
    key = key or secrets.token_hex(16)
    return lambda s: orders.place_order(s, None, ids[who], slot_key=LUNCH, items={ids["item"]: 1}, handover=handover,
                                        request_key=key)


def test_every_order_gets_its_own_number(ids):
    together([place(ids, who=who) for who in ("near", "new") * 12])
    with db.Session() as s:
        assert sorted(s.scalars(select(Order.number))) == list(range(101, 125))


def test_double_sending_makes_one_order_and_one_customer(ids):
    key = secrets.token_hex(16)
    new = {"name": "Twin Sample", "pay_type": "handover", "band_id": ""}
    done = together([lambda s: orders.order_by_phone(s, None, "9000000077", new, slot_key=LUNCH, request_key=key,
                                                     items={ids["item"]: 1}, handover="pickup")] * 6)
    assert len(set(done)) == 1
    with db.Session() as s:
        assert len(s.scalars(select(Customer).where(Customer.phone == "9000000077")).all()) == 1


def test_two_taps_move_one_step(ids, clock):
    [order_id] = together([place(ids)])
    clock(11)
    assert sorted(map(str, together([lambda s: orders.start_cooking(s, None, LUNCH)] * 4))) == [
        "1", *["err_none_to_cook"] * 3]
    done = together([lambda s: orders.advance(s, None, order_id, seen="cooking")] * 4)
    assert sorted(map(str, done)) == sorted([str(order_id), *["err_stale"] * 3])


def test_no_order_is_left_waiting_when_the_band_is_set_at_the_same_time(ids):
    def set_band(s):
        c = s.get(Customer, ids["new"])
        return orders.save_customer(s, c.id, name=c.name, phone=c.phone, address=c.address, pay_type=c.pay_type,
                                    band_id=str(ids["band"]))
    together([place(ids, who="new", handover="delivery") for _ in range(8)] + [set_band]
             + [place(ids, who="new", handover="delivery") for _ in range(8)])
    with db.Session() as s:
        assert set(s.scalars(select(Order.delivery_fee))) == {20}


def test_one_balance_is_not_spent_twice(ids):
    with db.Session() as s:  # leave enough for exactly three orders of ₹90
        ledger.refund(s, None, ids["new"], amount="4730", method="cash", note="test", request_key=secrets.token_hex(16))
        s.commit()
    done = together([place(ids, who="new") for _ in range(10)])
    assert done.count("err_low_balance") == 7
    with db.Session() as s:
        assert ledger.balance(s, ids["new"]) == 0


def test_double_sent_top_up_counts_once(ids):
    key = secrets.token_hex(16)
    together([lambda s: ledger.receive(s, None, ids["new"], amount="100", method="upi", request_key=key)] * 6)
    with db.Session() as s:
        assert ledger.balance(s, ids["new"]) == 5100


def test_one_order_goes_to_one_rider(ids, clock):
    order_ids = together([place(ids, handover="delivery") for _ in range(3)])
    clock(11)
    together([lambda s: orders.start_cooking(s, None, LUNCH)])
    done = together([lambda s, n=n: delivery.assign(s, None, order_ids[::-1] if n % 2 else order_ids, to="outside",
                                                    outside_name=f"Temp {n}") for n in range(6)])
    assert done.count("err_assigned") == 5
    with db.Session() as s:
        assert len(set(s.scalars(select(Order.run_id)))) == 1
