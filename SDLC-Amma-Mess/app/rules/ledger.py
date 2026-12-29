"""Every change to money. Lines are only ever added. Callers lock the customer first and commit after."""
import re

from sqlalchemy import case, func, select

from .. import db
from ..models import Customer, Entry
from .common import RuleError, clean_text, load, whole


def balance(s, customer_id):
    """Below zero means the customer owes money."""
    return s.scalar(select(func.coalesce(func.sum(Entry.amount), 0)).where(Entry.customer_id == customer_id))


def balances(s):
    """Rows of (customer, balance) for every customer."""
    total = func.coalesce(func.sum(Entry.amount), 0)
    return s.execute(select(Customer, total).outerjoin(Entry, Entry.customer_id == Customer.id)
                     .group_by(Customer.id).order_by(total, Customer.name)).all()


def _post(s, by, customer_id, kind, amount, **extra):
    entry = Entry(customer_id=customer_id, kind=kind, amount=amount, staff_id=by.id if by else None, at=db.now(),
                  **extra)
    s.add(entry)
    s.flush()
    return entry


# ---------- Orders ----------

def _should_be_charged(order):
    if order.status == "cancelled":
        return order.total if order.charged else 0
    if order.pay_method == "advance":
        return 0 if order.delivery_fee is None else order.total
    return order.total if order.finished else 0


def charged(s, order_id):
    """What this order has cost the customer so far."""
    return -s.scalar(select(func.coalesce(func.sum(Entry.amount), 0)).where(
        Entry.order_id == order_id, Entry.kind.in_(("charge", "return"))))


def settle(s, by, order):
    """Bring the account in line with the order after any change to it."""
    s.flush()
    already = charged(s, order.id)
    more = _should_be_charged(order) - already
    if order.pay_method == "advance" and order.status == "received":
        # A waiting order is not charged yet, but there must be enough for the part that is known.
        need = order.total if order.delivery_fee is None else _should_be_charged(order)
        if (more > 0 or order.delivery_fee is None) and balance(s, order.customer_id) + already < need:
            raise RuleError("err_low_balance")
    if more:
        _post(s, by, order.customer_id, "charge" if more > 0 else "return", -more, order_id=order.id)


def pay_order(s, by, order, method):
    _post(s, by, order.customer_id, "payment", order.total, method=method, order_id=order.id,
          note="" if by or not order.run else clean_text(f"Outside rider {order.run.name}", 120, "err_note"))


# ---------- Money given or returned at the counter ----------

def _start(s, customer_id, amount, method, request_key):
    """Check the form. Returns (customer, amount, the entry if this form was already saved)."""
    if not re.fullmatch(r"[0-9a-f]{32}", request_key or ""):
        raise RuleError("err_busy")
    customer = load(s, Customer, customer_id)
    done = s.scalar(select(Entry).where(Entry.request_key == request_key))
    amount = whole(amount, 1, 50_000, "err_amount")
    if method not in ("cash", "upi"):
        raise RuleError("err_method")
    return customer, amount, done


def _note(raw):
    return clean_text(raw, 120, "err_note") if (raw or "").strip() else ""


def receive(s, by, customer_id, *, amount, method, request_key, note=""):
    """An advance customer tops up. Anyone else can only pay what they owe."""
    customer, amount, done = _start(s, customer_id, amount, method, request_key)
    if done:
        return done
    if customer.pay_type != "advance" and amount > -balance(s, customer.id):
        raise RuleError("err_over_dues")
    return _post(s, by, customer.id, "topup" if customer.pay_type == "advance" else "payment", amount, method=method,
                 note=_note(note), request_key=request_key)


def refund(s, by, customer_id, *, amount, method, request_key, note=""):
    customer, amount, done = _start(s, customer_id, amount, method, request_key)
    if done:
        return done
    if amount > balance(s, customer.id):
        raise RuleError("err_over_balance")
    return _post(s, by, customer.id, "refund", -amount, method=method, note=clean_text(note, 120, "err_note"),
                 request_key=request_key)


def can_reverse(entry, reversed_ids):
    """Charges of open orders are corrected by changing or cancelling the order instead."""
    if entry.kind in ("return", "reversal") or entry.id in reversed_ids:
        return False
    return entry.kind != "charge" or entry.order.finished or entry.order.status == "cancelled"


def reverse(s, by, entry_id, *, note):
    customer_id = s.scalar(select(Entry.customer_id).where(Entry.id == entry_id)) if 0 < entry_id < 2**31 else None
    load(s, Customer, customer_id or 0)
    entry = s.get(Entry, entry_id)
    done = set(s.scalars(select(Entry.reverses_id).where(Entry.reverses_id == entry_id)))
    if not can_reverse(entry, done):
        raise RuleError("err_reversed")
    return _post(s, by, entry.customer_id, "reversal", -entry.amount, method=entry.method, order_id=entry.order_id,
                 note=clean_text(note, 120, "err_note"), reverses_id=entry.id)


# ---------- Statement ----------

def statement(s, customer_id, start, end):
    """(opening balance, [(entry, balance after it)], closing balance) for start <= time < end."""
    opening = s.scalar(select(func.coalesce(func.sum(case((Entry.at < start, Entry.amount), else_=0)), 0))
                       .where(Entry.customer_id == customer_id))
    rows, now = [], opening
    for entry in s.scalars(select(Entry).where(Entry.customer_id == customer_id, Entry.at >= start, Entry.at < end)
                           .order_by(Entry.id)):
        now += entry.amount
        rows.append((entry, now))
    return opening, rows, now
