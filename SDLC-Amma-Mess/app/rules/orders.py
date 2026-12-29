"""Every change to customers and orders. Callers commit."""
import re
from collections import namedtuple
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, text, update

from .. import db
from ..models import Customer, FeeBand, Meal, MenuItem, Order, OrderEvent, OrderItem
from . import ledger
from .common import RuleError, clean_text, load

FIRST_NUMBER = 101  # three digits, so a packet number is not mistaken for a quantity
MAX_QTY = 100
Slot = namedtuple("Slot", "key day meal closed")  # one meal on one day


# ---------- Meals and cut-offs ----------

def cutoff(day, meal):
    return datetime.combine(day, meal.cutoff, db.IST)


def _slot(day, meal):
    return Slot(f"{day}.{meal.id}", day, meal, db.now() >= cutoff(day, meal))


def slots(s):
    """Today's and tomorrow's meals."""
    today = db.now().date()
    meals = s.scalars(select(Meal).where(Meal.active).order_by(Meal.id)).all()
    return [_slot(day, meal) for day in (today, today + timedelta(days=1)) for meal in meals]


def slot(s, key):
    match = re.fullmatch(r"([0-9]{4}-[0-9]{2}-[0-9]{2})\.([0-9]{1,4})", key or "")
    try:
        day = date.fromisoformat(match[1]) if match else None
    except ValueError:
        day = None
    meal = s.get(Meal, int(match[2])) if day else None
    if meal is None:
        raise RuleError("err_slot")
    return _slot(day, meal)


# ---------- Customers ----------

def clean_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9][0-9]{9}", digits):
        raise RuleError("err_phone")
    return digits


def save_customer(s, customer_id, *, name, phone, address, pay_type, band_id, active=True, by=None):
    name, phone = clean_text(name, 60, "err_name"), clean_phone(phone)
    address = clean_text(address, 200, "err_address") if (address or "").strip() else ""
    if pay_type not in ("handover", "advance"):
        raise RuleError("err_pay_type")
    band = None
    if band_id:
        band = s.get(FeeBand, int(band_id)) if re.fullmatch(r"[0-9]{1,9}", band_id) else None
        if band is None:
            raise RuleError("err_missing")
    customer = load(s, Customer, customer_id) if customer_id is not None else Customer()
    if s.scalar(select(Customer.id).where(Customer.phone == phone, Customer.id != (customer_id or 0))):
        raise RuleError("err_phone_used")
    customer.name, customer.phone, customer.address = name, phone, address
    customer.pay_type, customer.band, customer.active = pay_type, band, active
    s.add(customer)
    s.flush()
    if band:  # deliveries that were waiting for the distance can now go ahead
        for order in s.scalars(select(Order).where(
                Order.customer_id == customer.id, Order.status == "received", Order.delivery_fee.is_(None))
                .order_by(Order.id).with_for_update().execution_options(populate_existing=True)).all():
            order.delivery_fee = band.fee
            if order.pay_method == "advance" and ledger.balance(s, customer.id) < order.total:
                order.pay_method = "handover"  # the fee was not known before, and now the balance is too low
            ledger.settle(s, by, order)
    return customer


# ---------- Orders ----------

def _event(s, order_id, what, by):
    s.add(OrderEvent(order_id=order_id, what=what, staff_id=by.id if by else None, at=db.now()))


def _set_items(s, order, wanted):
    """wanted is {item id: quantity}. Items already ordered keep their price, and stay even if now finished."""
    wanted = {i: q for i, q in wanted.items() if q}
    if not wanted:
        raise RuleError("err_items")
    old = {i.item_id: i for i in order.items}
    for item_id, qty in wanted.items():
        if not 0 < qty <= MAX_QTY:
            raise RuleError("err_qty")
        had = old.get(item_id)
        if had and qty <= had.qty:
            had.qty = qty
            continue
        item = s.get(MenuItem, item_id)
        if item is None or not item.available or order.meal_id not in [m.id for m in item.meals]:
            raise RuleError("err_finished")
        if had:
            had.qty = qty
        else:
            order.items.append(OrderItem(item_id=item.id, name_en=item.name_en, name_ta=item.name_ta,
                                         price=item.price, qty=qty))
    for item_id, had in old.items():
        if item_id not in wanted:
            order.items.remove(had)


def _set_handover(order, customer, handover):
    if handover not in ("pickup", "delivery"):
        raise RuleError("err_handover")
    if handover == order.handover:
        return
    if handover == "delivery" and not customer.address:
        raise RuleError("err_address")
    order.handover = handover
    order.address = customer.address if handover == "delivery" else ""
    order.delivery_fee = 0 if handover == "pickup" else customer.band.fee if customer.band else None


def _set_pay(order, customer, pay):
    """Only customers who pay in advance can use a balance. They may still pay for one order at handover."""
    if customer.pay_type == "advance":
        if pay not in ("advance", "handover"):
            raise RuleError("err_pay")
        order.pay_method = pay
    elif not order.id:
        order.pay_method = "handover"


def place_order(s, by, customer_id, *, slot_key, items, handover, request_key, late_reason="", pay="advance"):
    """Sending the same request_key again returns the first order."""
    if not re.fullmatch(r"[0-9a-f]{32}", request_key or ""):
        raise RuleError("err_slot")
    customer = load(s, Customer, customer_id)
    where = slot(s, slot_key)
    # One order at a time gets a number for this day.
    s.execute(text("SELECT pg_advisory_xact_lock(1, :day)"), {"day": where.day.toordinal()})
    first = s.scalar(select(Order).where(Order.request_key == request_key))
    if first:
        return first
    today = db.now().date()
    if not customer.active:
        raise RuleError("err_customer_off")
    if not where.meal.active or not today <= where.day <= today + timedelta(days=1):
        raise RuleError("err_slot")
    late_reason = clean_text(late_reason, 120, "err_late") if where.closed else ""
    last = s.scalar(select(func.max(Order.number)).where(Order.day == where.day))
    order = Order(day=where.day, number=(last or FIRST_NUMBER - 1) + 1, customer=customer, meal=where.meal,
                  meal_id=where.meal.id, status="received", late_reason=late_reason, request_key=request_key)
    with s.no_autoflush:
        _set_pay(order, customer, pay)
        _set_handover(order, customer, handover)
        _set_items(s, order, items)
    s.add(order)
    s.flush()
    _event(s, order.id, "received", by)
    ledger.settle(s, by, order)
    return order


def order_by_phone(s, by, phone, new_customer, *, address="", **order):
    """Place an order for this phone number, first adding the customer if they are new."""
    phone = clean_phone(phone)
    s.execute(text("SELECT pg_advisory_xact_lock(2, hashtext(:phone))"), {"phone": phone})
    customer = s.scalar(select(Customer).where(Customer.phone == phone))
    if customer is None:
        customer = save_customer(s, None, phone=phone, address=address, **new_customer)
        order["pay"] = "handover"  # a new customer has no balance yet
    elif address.strip() and not customer.address:
        load(s, Customer, customer.id).address = clean_text(address, 200, "err_address")
        s.flush()
    return place_order(s, by, customer.id, **order)


def _load_order(s, order_id, seen):
    # Lock the customer before the order, in the same sequence as save_customer.
    load(s, Customer, s.scalar(select(Order.customer_id).where(Order.id == order_id)) or 0)
    order = load(s, Order, order_id)
    if order.status != seen:  # someone else was faster, or this was a double tap
        raise RuleError("err_stale")
    return order


def change_order(s, by, order_id, *, seen_items, items, handover, pay="advance"):
    order = _load_order(s, order_id, "received")
    if seen_items != fingerprint(order):
        raise RuleError("err_stale")
    _set_pay(order, order.customer, pay)
    _set_handover(order, order.customer, handover)
    _set_items(s, order, items)
    _event(s, order.id, "changed", by)
    ledger.settle(s, by, order)
    return order


def fingerprint(order):
    """Shows whether an order changed after a form was opened."""
    return ",".join([order.handover, order.pay_method, *(f"{i.item_id}x{i.qty}" for i in sorted(order.items, key=lambda i: i.item_id))])


def cancel_order(s, by, order_id, *, seen, charge):
    order = _load_order(s, order_id, seen)
    if not can_cancel(order):
        raise RuleError("err_cancel")
    if db.now() < cutoff(order.day, order.meal):
        order.charged = False
    elif charge not in ("yes", "no"):
        raise RuleError("err_charge")
    else:
        order.charged = charge == "yes"
    order.status = "cancelled"
    _event(s, order.id, "cancelled", by)
    ledger.settle(s, by, order)
    return order


def can_cancel(order):
    return order.status in ("received", "cooking", "ready") or (
        order.status == "picked_up" and order.handover == "delivery")


def next_status(order):
    """The next step for one order. Cooking is started for the whole meal instead."""
    if order.status == "picked_up" and order.handover == "delivery":
        return "delivered"
    return {"cooking": "ready", "ready": "picked_up"}.get(order.status)


def needs_payment(order):
    """The next step hands food to a customer who pays now."""
    step = next_status(order)
    return order.pay_method == "handover" and (
        step == "delivered" or (step == "picked_up" and order.handover == "pickup"))


def advance(s, by, order_id, *, seen, paid=""):
    order = _load_order(s, order_id, seen)
    step = next_status(order)
    if step is None:
        raise RuleError("err_stale")
    if step == "picked_up" and order.handover == "delivery" and not order.run_id:
        raise RuleError("err_no_rider")
    collect = needs_payment(order)
    if collect and paid not in ("cash", "upi", "none"):
        raise RuleError("err_paid")
    order.status = step
    _event(s, order.id, step, by)
    ledger.settle(s, by, order)
    if collect and paid != "none":
        ledger.pay_order(s, by, order, paid)
    return order


def start_cooking(s, by, slot_key):
    """Move the meal's received orders to cooking, except deliveries still waiting for a distance."""
    where = slot(s, slot_key)
    if not where.closed:
        raise RuleError("err_not_closed")
    ids = s.scalars(update(Order).where(
        Order.day == where.day, Order.meal_id == where.meal.id, Order.status == "received",
        Order.delivery_fee.is_not(None)).values(status="cooking").returning(Order.id)).all()
    if not ids:
        raise RuleError("err_none_to_cook")
    for order_id in ids:
        _event(s, order_id, "cooking", by)
    return len(ids)
