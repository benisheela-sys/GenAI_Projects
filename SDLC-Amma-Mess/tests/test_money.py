"""Balances, payments, dues and statements."""
import re
import secrets
from datetime import datetime

import pytest
from conftest import LUNCH
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import db
from app.models import Entry, Order
from app.rules import delivery, ledger, orders, setup
from app.rules.common import RuleError


def key():
    return secrets.token_hex(16)


def refused(code, do, *args, **kwargs):
    with pytest.raises(RuleError) as e:
        do(*args, **kwargs)
    assert e.value.code == code


@pytest.fixture
def m(s, people, shop):
    """Short names for the actions. Devi pays in advance, starts with ₹300 here and has no distance band."""
    class M:
        by, devi, mani = people["counter"], shop.new.id, shop.near.id

        def bal(self, who):
            return ledger.balance(s, who)

        def place(self, who, qty=1, handover="pickup", pay="advance", **extra):
            return orders.place_order(s, self.by, who, slot_key=LUNCH, items={shop.meals.id: qty}, handover=handover,
                                      request_key=key(), pay=pay, **extra)

        def change(self, o, qty, handover="pickup", pay="advance"):
            s.flush()
            return orders.change_order(s, self.by, o.id, seen_items=orders.fingerprint(o), items={shop.meals.id: qty},
                                       handover=handover, pay=pay)

        def cancel(self, o, charge=""):
            return orders.cancel_order(s, self.by, o.id, seen=o.status, charge=charge)

        def hand_over(self, o, paid):
            orders.start_cooking(s, self.by, LUNCH)
            s.refresh(o)
            if o.handover == "delivery":
                self.assign(o)
            while not o.finished:
                orders.advance(s, self.by, o.id, seen=o.status, paid=paid)

        def assign(self, o):
            delivery.assign(s, self.by, [o.id], to=f"staff:{people['rider'].id}")

        def band(self):
            c = shop.new
            orders.save_customer(s, c.id, name=c.name, phone=c.phone, address=c.address, pay_type="advance",
                                 band_id=str(shop.band.id), by=self.by)

        def receive(self, who, amount, **extra):
            return ledger.receive(s, self.by, who, **{"amount": amount, "method": "cash", "request_key": key()} | extra)

    ledger.refund(s, people["owner"], shop.new.id, amount="4700", method="cash", note="start", request_key=key())
    return M()


def test_advance_is_taken_when_the_order_is_saved(m):
    m.place(m.devi, 2)
    assert m.bal(m.devi) == 120
    refused("err_low_balance", m.place, m.devi, 2)
    m.place(m.devi, 2, pay="handover")  # can still pay at handover
    assert m.bal(m.devi) == 120
    refused("err_pay", m.place, m.devi, pay="")


def test_exact_balance_is_enough(m):
    m.receive(m.devi, "60")
    m.place(m.devi, 4)
    assert m.bal(m.devi) == 0


def test_changing_an_advance_order_moves_the_difference(m):
    o = m.place(m.devi, 1)
    m.change(o, 3)
    assert m.bal(m.devi) == 30
    refused("err_low_balance", m.change, o, 4)


def test_smaller_or_switched_order_returns_money(m):
    o = m.place(m.devi, 3)
    m.change(o, 1)
    assert m.bal(m.devi) == 210
    m.change(o, 5, pay="handover")
    assert m.bal(m.devi) == 300


def test_cancelling_before_and_after_the_cutoff(m, clock):
    m.cancel(m.place(m.devi, 1))
    assert m.bal(m.devi) == 300
    keep, back, mani = m.place(m.devi, 1), m.place(m.devi, 1), m.place(m.mani, 1)
    clock(11)
    m.cancel(keep, "yes")
    m.cancel(back, "no")
    m.cancel(mani, "yes")
    assert (m.bal(m.devi), m.bal(m.mani)) == (210, -90)


def test_waiting_delivery_is_taken_when_the_distance_is_set(m, s):
    o = m.place(m.devi, 1, "delivery")
    assert m.bal(m.devi) == 300
    refused("err_low_balance", m.place, m.devi, 4, "delivery")
    m.band()
    assert (o.pay_method, m.bal(m.devi)) == ("advance", 190)  # 90 and the 20 fee


def test_waiting_delivery_falls_back_to_handover(m):
    first, second = m.place(m.devi, 2, "delivery"), m.place(m.devi, 2, "delivery")
    m.band()
    assert [first.pay_method, second.pay_method] == ["advance", "handover"] and m.bal(m.devi) == 100


@pytest.mark.parametrize("paid, after", [("cash", 0), ("upi", 0), ("none", -110)])
def test_payment_at_handover(m, s, clock, paid, after):
    o = m.place(m.mani, 1, "delivery")
    clock(11)
    assert m.bal(m.mani) == 0
    m.hand_over(o, paid)
    assert (o.status, m.bal(m.mani)) == ("delivered", after)


def test_rider_taking_the_food_is_not_yet_a_payment(m, s, clock):
    o = m.place(m.mani, 1, "delivery")
    clock(11)
    orders.start_cooking(s, m.by, LUNCH)
    s.refresh(o)
    m.assign(o)
    orders.advance(s, m.by, o.id, seen="cooking")
    orders.advance(s, m.by, o.id, seen="ready")
    assert (o.status, m.bal(m.mani)) == ("picked_up", 0)
    refused("err_paid", orders.advance, s, m.by, o.id, seen="picked_up")


def test_advance_order_needs_no_payment_at_handover(m, clock):
    o = m.place(m.devi, 1)
    clock(11)
    m.hand_over(o, "")
    assert o.finished and m.bal(m.devi) == 210


def test_paying_dues(m, clock):
    o = m.place(m.mani, 2)
    clock(11)
    m.hand_over(o, "none")
    refused("err_over_dues", m.receive, m.mani, "181")
    assert m.receive(m.mani, "100").kind == "payment" and m.bal(m.mani) == -80
    m.receive(m.mani, "80")
    refused("err_over_dues", m.receive, m.mani, "1")


def test_money_form_checks_and_double_sending(m):
    for bad in ("0", "-5", "1.5", "50001", "", "x"):
        refused("err_amount", m.receive, m.devi, bad)
    refused("err_method", m.receive, m.devi, "5", method="card")
    refused("err_busy", m.receive, m.devi, "5", request_key="")
    same = key()
    assert m.receive(m.devi, "50", request_key=same).id == m.receive(m.devi, "50", request_key=same).id
    assert m.bal(m.devi) == 350


def test_refund_and_undo(m, s, people, clock):
    owner = people["owner"]
    refund = {"method": "upi", "note": "Moving away"}
    refused("err_over_balance", ledger.refund, s, owner, m.devi, amount="301", request_key=key(), **refund)
    refused("err_note", ledger.refund, s, owner, m.devi, amount="1", method="upi", note=" ", request_key=key())
    line = ledger.refund(s, owner, m.devi, amount="300", request_key=key(), **refund)
    assert m.bal(m.devi) == 0
    refused("err_note", ledger.reverse, s, owner, line.id, note="")
    back = ledger.reverse(s, owner, line.id, note="Typed twice")
    assert m.bal(m.devi) == 300
    refused("err_reversed", ledger.reverse, s, owner, line.id, note="again")
    refused("err_reversed", ledger.reverse, s, owner, back.id, note="again")
    refused("err_missing", ledger.reverse, s, owner, 999999, note="x")


def test_a_charge_can_be_undone_only_after_the_order_is_over(m, s, people, clock):
    o = m.place(m.devi, 1)
    charge = s.scalars(select(Entry).where(Entry.order_id == o.id)).one()
    refused("err_reversed", ledger.reverse, s, people["owner"], charge.id, note="wrong")
    clock(11)
    m.hand_over(o, "")
    ledger.reverse(s, people["owner"], charge.id, note="Bad food")
    assert m.bal(m.devi) == 300


def test_database_refuses_to_edit_or_delete_money(s, shop):
    for change in ("UPDATE ledger SET amount = 1", "DELETE FROM ledger"):
        with pytest.raises(DBAPIError, match="cannot be changed"), s.begin_nested():
            s.execute(text(change))


def test_price_change_does_not_change_the_balance(m, s, shop):
    o = m.place(m.devi, 1)
    setup.save_item(s, shop.meals.id, name_en="Meals", name_ta="x", price="150", meal_ids=[2])
    m.change(o, 1)
    assert m.bal(m.devi) == 210


def test_statement_months(m, s, monkeypatch):
    monkeypatch.setattr(db, "now", lambda: datetime(2027, 1, 31, 23, 59, tzinfo=db.IST))
    m.receive(m.devi, "100")
    monkeypatch.setattr(db, "now", lambda: datetime(2027, 2, 1, 0, 0, tzinfo=db.IST))
    m.receive(m.devi, "7")
    jan, feb, mar = (datetime(2027, n, 1, tzinfo=db.IST) for n in (1, 2, 3))
    assert ledger.statement(s, m.devi, jan, feb)[2] == 400
    opening, rows, closing = ledger.statement(s, m.devi, feb, mar)
    assert (opening, [(x.amount, after) for x, after in rows], closing) == (400, [(7, 407)], 407)


# ---------- Pages ----------

def test_counter_money_pages(as_role, m, s, clock):
    o = m.place(m.mani, 2)
    clock(11)
    m.hand_over(o, "none")
    s.commit()
    c = as_role("counter")
    text = c.get("/counter/money").text
    assert "Mani Sample" in text and "₹180" in text and "₹300" in text and "Low balances: 0" in text
    assert "owes ₹180" in c.get(f"/counter/orders/{o.id}").text
    page = f"/counter/customers/{m.mani}"
    form = {"request_key": key(), "amount": "500", "method": "upi", "note": "Paid at shop"}
    r = c.post(page + "/receive", data=form)
    assert r.status_code == 400 and 'value="500"' in r.text and 'value="Paid at shop"' in r.text
    assert c.post(page + "/receive", data=form | {"amount": "180"}).status_code == 303
    assert "Nobody owes money" in c.get("/counter/money").text
    text = c.get(page).text
    assert "Paid at shop" in text and "Undo" not in text and "Refund" not in text
    c.post(f"/counter/customers/{m.devi}/receive", data=form | {"request_key": key(), "amount": "50"})
    text = c.get(f"/counter/customers/{m.devi}/statement?month=2027-01").text
    assert "January 2027" in text and "₹350" in text and "wa.me/919000000002" in text
    assert c.get(f"/counter/customers/{m.devi}/statement?month=2026-12").text.count("₹0") >= 2
    for bad in ("x", "2027-13", "0000-01", "9999-12"):
        assert c.get(f"/counter/customers/{m.devi}/statement?month={bad}").status_code == 400


def test_owner_refund_and_undo_pages(as_role, m, s):
    s.commit()
    c = as_role("owner")
    page = f"/counter/customers/{m.devi}"
    good = {"request_key": key(), "amount": "250", "method": "cash", "note": "Asked for it"}
    assert c.post(f"/owner/customers/{m.devi}/refund", data=good | {"amount": "999"}).status_code == 400
    assert c.post(f"/owner/customers/{m.devi}/refund", data=good).status_code == 303
    assert "Low balance" in c.get(page).text and "Low balances: 1" in c.get("/counter/money").text
    undo = re.search(r'action="(/owner/ledger/\d+/undo)"', c.get(page).text)[1]
    assert c.post(undo, data={"note": ""}).status_code == 400
    assert c.post(undo, data={"note": "Mistake"}).status_code == 303
    assert "cannot be undone" in c.post(undo, data={"note": "Mistake"}).text


def test_order_form_offers_the_balance_only_to_advance_customers(as_role, m, s, shop):
    s.commit()
    c = as_role("counter")
    form = c.get(f"/counter/new?phone=9000000002&slot={LUNCH}").text
    assert "From the balance (₹300)" in form
    assert "From the balance" not in c.get(f"/counter/new?phone=9000000001&slot={LUNCH}").text
    data = {"request_key": key(), "phone": "9000000002", "slot": LUNCH, "handover": "pickup", "pay": "advance"}
    assert "balance is too low" in c.post("/counter/new", data=data | {f"q_{shop.meals.id}": "4"}).text
    c.post("/counter/new", data=data | {f"q_{shop.meals.id}": "2"})
    o = s.scalars(select(Order)).one()
    text = c.get(f"/counter/orders/{o.id}").text
    assert "Paid from the balance" in text and "Low balance: ₹120" in text
    assert "From the balance (₹120)" in c.get(f"/counter/orders/{o.id}/change").text
