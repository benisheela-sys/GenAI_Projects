"""Counter pages: order list, order entry, one order, customers."""
import secrets
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from .. import db, reports
from ..auth import allow
from ..db import get_session
from ..models import CashCheck, Customer, Entry, FeeBand, MenuItem, Order, Run, Staff, get_settings
from ..rules import delivery, ledger, orders
from ..rules.common import RuleError
from ..web import go, money, page, quantities, remember, save

router = APIRouter(prefix="/counter", dependencies=[Depends(remember)])
counter = allow("counter")
ID = 2**31


def _get(s, model, row_id):
    row = s.get(model, row_id) if 0 < row_id < ID else None
    if row is None:
        raise HTTPException(404)
    return row


def _new_count(s, day, meal_id):
    """How many orders the Start cooking button will move."""
    return len(s.scalars(select(Order.id).where(Order.day == day, Order.meal_id == meal_id, Order.status == "received",
                                                Order.delivery_fee.is_not(None))).all())


# ---------- Orders ----------

@router.get("")
def order_list(request: Request, slot: str = "", me=Depends(counter), s=Depends(get_session), error=None):
    today, choices = db.now().date(), orders.slots(s)
    chosen = next((c for c in choices if c.key == slot), None)
    query = select(Order).options(selectinload(Order.items), selectinload(Order.customer), selectinload(Order.meal),
                                  selectinload(Order.run).selectinload(Run.rider))
    if chosen:
        query = query.where(Order.day == chosen.day, Order.meal_id == chosen.meal.id)
    else:  # today, and anything left unfinished from earlier days
        query = query.where(or_(Order.day == today, (Order.day < today) & (
            Order.status.in_(("received", "cooking", "ready"))
            | ((Order.status == "picked_up") & (Order.handover == "delivery")))))
    found = s.scalars(query.order_by(Order.day, Order.meal_id, Order.number)).all()
    groups = [("Waiting for a distance band", [o for o in found if o.waiting]),
              ("Ready", [o for o in found if o.status == "ready"]),
              ("With the rider", [o for o in found if o.status == "picked_up" and o.handover == "delivery"]),
              ("Cooking", [o for o in found if o.status == "cooking"]),
              ("Received", [o for o in found if o.status == "received" and not o.waiting])]
    finished = [o for o in found if not orders.can_cancel(o)]
    return page(request, "counter_list.html", me, error=error, slots=choices, chosen=chosen, groups=groups,
                finished=finished, next_status=orders.next_status, needs_payment=orders.needs_payment, late=reports.late_ids(s),
                new=_new_count(s, chosen.day, chosen.meal.id) if chosen else 0)


@router.get("/find")
def find(request: Request, number: str = "", me=Depends(counter), s=Depends(get_session)):
    number = number.strip()
    if not number:
        return order_list(request, "", me, s, "err_number")
    found = s.scalar(select(Order.id).where(Order.day == db.now().date(), Order.number == int(number))) if (
        number.isascii() and number.isdigit() and len(number) < 7) else None
    if found:
        return go(f"/counter/orders/{found}")
    return page(request, "order_missing.html", me, 404, number=number)


@router.post("/start")
def start(request: Request, slot: str = Form(""), me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: orders.start_cooking(s, me, slot), f"/counter?slot={slot}",
                lambda code: order_list(request, slot, me, s, code))


@router.get("/new")
def new_order(request: Request, phone: str = "", slot: str = "", me=Depends(counter), s=Depends(get_session),
              error=None):
    """First the phone number and meal, then the order itself."""
    choices, form = orders.slots(s), None
    if phone or slot:
        try:
            phone, where = orders.clean_phone(phone), orders.slot(s, slot)
            if where.key not in [c.key for c in choices]:
                raise RuleError("err_slot")
            form = where
        except RuleError as refused:
            error = refused.code
    if form is None:
        first_open = next((c.key for c in choices if not c.closed), "")
        return page(request, "order_start.html", me, error=error, slots=choices, phone=phone, slot=slot or first_open)
    customer = s.scalar(select(Customer).where(Customer.phone == phone))
    return page(request, "order_new.html", me, error=error, where=form, phone=phone, customer=customer,
                balance=ledger.balance(s, customer.id) if customer else 0, items=_offered(s, form.meal),
                bands=_bands(s), had={}, request_key=secrets.token_hex(16))


def _low(s, customer, balance):
    return customer.pay_type == "advance" and balance < int(get_settings(s)["low_balance"])


def _paid(s, order):
    """How this order was paid at handover, if it was and the payment was not undone."""
    line = s.scalar(select(Entry).where(Entry.order_id == order.id, Entry.kind == "payment"))
    undone = line and s.scalar(select(Entry.id).where(Entry.reverses_id == line.id))
    return line.method if line and not undone else None


def _bands(s):
    return s.scalars(select(FeeBand).order_by(FeeBand.up_to_km)).all()


def _offered(s, meal):
    return s.scalars(select(MenuItem).where(MenuItem.available, MenuItem.meals.contains(meal))
                     .order_by(MenuItem.name_en)).all()


@router.post("/new")
def new_order_save(request: Request, phone: str = Form(""), slot: str = Form(""), request_key: str = Form(""),
                   name: str = Form(""), address: str = Form(""), pay_type: str = Form(""), band: str = Form(""),
                   handover: str = Form(""), late_reason: str = Form(""), pay: str = Form(""), me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: orders.order_by_phone(
        s, me, phone, {"name": name, "pay_type": pay_type, "band_id": band}, address=address, slot_key=slot,
        items=quantities(request.state.typed), handover=handover, request_key=request_key, late_reason=late_reason, pay=pay),
        lambda order: f"/counter/orders/{order.id}", lambda code: new_order(request, phone, slot, me, s, code))


@router.get("/orders/{order_id}")
def order_page(request: Request, order_id: int, me=Depends(counter), s=Depends(get_session), error=None):
    order = _get(s, Order, order_id)
    balance = ledger.balance(s, order.customer_id)
    return page(request, "order.html", me, error=error, o=order, balance=balance, low=_low(s, order.customer, balance),
                collect=orders.needs_payment(order), paid=_paid(s, order), step=orders.next_status(order),
                can_cancel=orders.can_cancel(order), closed=db.now() >= orders.cutoff(order.day, order.meal),
                new=_new_count(s, order.day, order.meal_id))


@router.post("/orders/{order_id}/next")
def order_next(request: Request, order_id: int, seen: str = Form(""), back: str = Form(""), paid: str = Form(""), me=Depends(counter),
               s=Depends(get_session)):
    # "back" is only ever a meal key, so it cannot send staff to another site.
    url = f"/counter/orders/{order_id}" if not back else "/counter" if back == "all" else f"/counter?slot={back[:20]}"
    return save(s, lambda: orders.advance(s, me, order_id, seen=seen, paid=paid), url,
                lambda code: order_page(request, order_id, me, s, code))


@router.post("/orders/{order_id}/cancel")
def order_cancel(request: Request, order_id: int, seen: str = Form(""), charge: str = Form(""), me=Depends(counter),
                 s=Depends(get_session)):
    return save(s, lambda: orders.cancel_order(s, me, order_id, seen=seen, charge=charge),
                f"/counter/orders/{order_id}", lambda code: order_page(request, order_id, me, s, code))


@router.get("/orders/{order_id}/change")
def order_change(request: Request, order_id: int, me=Depends(counter), s=Depends(get_session), error=None):
    order = _get(s, Order, order_id)
    if order.status != "received" or error == "err_stale":
        return order_page(request, order_id, me, s, "err_stale")
    had = {i.item_id: i for i in order.items}
    offered = [i for i in _offered(s, order.meal) if i.id not in had]
    return page(request, "order_change.html", me, error=error, o=order, had=had, items=offered,
                balance=ledger.balance(s, order.customer_id),
                seen_items=orders.fingerprint(order))


@router.post("/orders/{order_id}/change")
def order_change_save(request: Request, order_id: int, seen_items: str = Form(""), handover: str = Form(""),
                      pay: str = Form(""), me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: orders.change_order(s, me, order_id, seen_items=seen_items, handover=handover, pay=pay,
                                               items=quantities(request.state.typed)),
                f"/counter/orders/{order_id}", lambda code: order_change(request, order_id, me, s, code))


# ---------- Customers ----------

@router.get("/customers")
def customers(request: Request, q: str = "", me=Depends(counter), s=Depends(get_session)):
    q, query = " ".join(q.split())[:60], select(Customer).options(selectinload(Customer.band))
    if q:
        digits = "".join(q.split())
        query = query.where(or_(Customer.name.icontains(q, autoescape=True),
                                Customer.phone.contains(digits, autoescape=True)))
    found = s.scalars(query.order_by(Customer.active.desc(), Customer.name).limit(51)).all()
    return page(request, "customers.html", me, people=found[:50], more=len(found) > 50, q=q)


@router.get("/customers/new")
def customer_new(request: Request, me=Depends(counter), s=Depends(get_session), error=None):
    return page(request, "customer.html", me, error=error, c=None, bands=_bands(s))


@router.post("/customers/new")
def customer_add(request: Request, name: str = Form(""), phone: str = Form(""), address: str = Form(""),
                 pay_type: str = Form(""), band: str = Form(""), me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: orders.save_customer(s, None, name=name, phone=phone, address=address, pay_type=pay_type,
                                                band_id=band, by=me),
                "/counter/customers", lambda code: customer_new(request, me, s, code))


@router.get("/customers/{customer_id}")
def customer_page(request: Request, customer_id: int, me=Depends(counter), s=Depends(get_session), error=None):
    customer = _get(s, Customer, customer_id)
    waiting = s.scalars(select(Order).where(Order.customer_id == customer.id, Order.status == "received",
                                            Order.delivery_fee.is_(None))).all()
    lines = s.scalars(select(Entry).where(Entry.customer_id == customer.id).order_by(Entry.id.desc()).limit(10)).all()
    undone = set(s.scalars(select(Entry.reverses_id).where(Entry.reverses_id.in_([x.id for x in lines]))))
    balance = ledger.balance(s, customer.id)
    return page(request, "customer.html", me, error=error, c=customer, bands=_bands(s), waiting=waiting,
                balance=balance, low=_low(s, customer, balance), lines=lines,
                undoable={x.id for x in lines if ledger.can_reverse(x, undone)}, request_key=secrets.token_hex(16))


@router.post("/customers/{customer_id}")
def customer_save(request: Request, customer_id: int, name: str = Form(""), phone: str = Form(""),
                  address: str = Form(""), pay_type: str = Form(""), band: str = Form(""), active: str = Form(""),
                  me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: orders.save_customer(s, customer_id, name=name, phone=phone, address=address,
                                                pay_type=pay_type, band_id=band, active=active == "1", by=me),
                f"/counter/customers/{customer_id}", lambda code: customer_page(request, customer_id, me, s, code))


# ---------- Money ----------

@router.post("/customers/{customer_id}/receive")
def receive(request: Request, customer_id: int, amount: str = Form(""), method: str = Form(""), note: str = Form(""),
            request_key: str = Form(""), me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: ledger.receive(s, me, customer_id, amount=amount, method=method, note=note,
                                          request_key=request_key),
                f"/counter/customers/{customer_id}", lambda code: customer_page(request, customer_id, me, s, code))


@router.get("/customers/{customer_id}/statement")
def statement(request: Request, customer_id: int, month: str = "", me=Depends(counter), s=Depends(get_session)):
    customer, now = _get(s, Customer, customer_id), db.now()
    try:
        start = datetime.strptime(month or f"{now:%Y-%m}", "%Y-%m").replace(tzinfo=db.IST)
        end = start.replace(year=start.year + start.month // 12, month=start.month % 12 + 1)
    except ValueError:
        return page(request, "missing.html", me, 400, code=400)
    opening, rows, closing = ledger.statement(s, customer.id, start, end)
    spent = -sum(x.amount for x, _ in rows if x.kind in ("charge", "return"))
    text = (f"Amma Mess, {start:%B %Y}\nStart: {money(opening)}\nOrders: ₹{spent}\n"
            f"Paid and corrected: ₹{closing - opening + spent}\n"
            f"{'You owe' if closing < 0 else 'Balance'}: ₹{abs(closing)}")
    return page(request, "statement.html", me, c=customer, start=start, opening=opening, rows=rows,
                closing=closing, share=f"https://wa.me/91{customer.phone}?text={quote(text)}")


def money_figures(s):
    everyone = ledger.balances(s)
    dues = [(c, -b) for c, b in everyone if b < 0]
    low = [(c, b) for c, b in everyone if b >= 0 and c.active and _low(s, c, b)]
    return {"dues": dues, "low": low, "total": sum(b for _, b in dues), "held": sum(b for _, b in everyone if b > 0)}


@router.get("/money")
def money_page(request: Request, me=Depends(counter), s=Depends(get_session)):
    return page(request, "money.html", me, **money_figures(s))


# ---------- Deliveries ----------

@router.get("/deliveries")
def deliveries(request: Request, me=Depends(counter), s=Depends(get_session), error=None):
    today = db.now().date()
    full = select(Order).options(selectinload(Order.items), selectinload(Order.customer).selectinload(Customer.band),
                                 selectinload(Order.meal), selectinload(Order.run).selectinload(Run.rider))
    going = s.scalars(full.where(Order.handover == "delivery", Order.status.in_(("cooking", "ready", "picked_up")))
                      .order_by(Order.day, Order.meal_id, Order.number)).all()
    rounds = {}
    for o in going:
        if o.run:
            rounds.setdefault(o.run, []).append(o)
    links = s.scalars(select(Run).where(Run.token.is_not(None), Run.day == today, Run.check_id.is_(None))
                      .order_by(Run.id)).all()
    for run in links:  # an outside round with nothing left still shows, so its link can be stopped
        rounds.setdefault(run, [])
    riders = s.scalars(select(Staff).where(Staff.role == "rider", Staff.active).order_by(Staff.name)).all()
    base = str(request.base_url).rstrip("/")
    return page(request, "deliveries.html", me, error=error, free=[o for o in going if not o.run], riders=riders,
                links=links, rounds=sorted(rounds.items(), key=lambda pair: pair[0].id), today=today,
                link=lambda run: f"{base}/r/{run.token}",
                share=lambda run: "https://wa.me/?text=" + quote(f"Amma Mess deliveries: {base}/r/{run.token}"))


@router.post("/deliveries")
def assign(request: Request, order: list[int] = Form([]), to: str = Form(""), outside_name: str = Form(""),
           me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: delivery.assign(s, me, order, to=to, outside_name=outside_name), "/counter/deliveries",
                lambda code: deliveries(request, me, s, code))


@router.post("/deliveries/orders/{order_id}/remove")
def unassign(request: Request, order_id: int, me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: delivery.unassign(s, order_id), "/counter/deliveries",
                lambda code: deliveries(request, me, s, code))


@router.post("/deliveries/rounds/{run_id}/stop")
def stop_link(request: Request, run_id: int, me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: delivery.stop_link(s, run_id), "/counter/deliveries",
                lambda code: deliveries(request, me, s, code))


@router.get("/cash")
def cash(request: Request, me=Depends(counter), s=Depends(get_session), error=None):
    done = s.scalars(select(CashCheck).order_by(CashCheck.id.desc()).limit(10)).all()
    return page(request, "cash.html", me, error=error, people=delivery.cash_waiting(s), done=done)


@router.post("/cash")
def cash_save(request: Request, run: list[int] = Form([]), expected: str = Form(""), counted: str = Form(""),
              note: str = Form(""), me=Depends(counter), s=Depends(get_session)):
    return save(s, lambda: delivery.check_cash(s, me, run, expected=expected, counted=counted, note=note),
                "/counter/cash", lambda code: cash(request, me, s, code))
