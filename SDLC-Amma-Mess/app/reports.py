"""Read-only figures for the owner."""
from datetime import datetime, time, timedelta
from pathlib import Path

from sqlalchemy import case, func, or_, select

from . import config, db
from .models import Entry, Meal, Order, OrderItem, Staff, get_settings
from .rules.orders import cutoff

# Orders that count as sales: everything except orders cancelled without a charge and deliveries still
# waiting for a distance band.
COUNTS = or_(Order.status != "cancelled", Order.charged) & Order.delivery_fee.is_not(None)
OPEN_DELIVERY = (Order.handover == "delivery") & Order.status.in_(("received", "cooking", "ready", "picked_up"))


def _span(first, last):
    """The moments a range of days starts and ends, in India time."""
    return (datetime.combine(first, time(0), db.IST), datetime.combine(last + timedelta(days=1), time(0), db.IST))


def sales(s, first, last):
    here = Order.day.between(first, last) & COUNTS
    items = s.execute(select(OrderItem.item_id, func.max(OrderItem.name_en), func.sum(OrderItem.qty),
                             func.sum(OrderItem.qty * OrderItem.price)).join(Order, Order.id == OrderItem.order_id)
                      .where(here).group_by(OrderItem.item_id).order_by(func.sum(OrderItem.qty).desc())).all()
    food = (select(OrderItem.order_id, func.sum(OrderItem.qty * OrderItem.price).label("food"))
            .group_by(OrderItem.order_id).subquery())
    amount = func.sum(food.c.food + Order.delivery_fee)
    rows = select(func.count(Order.id), amount).join(food, food.c.order_id == Order.id).where(here)
    return {
        "items": [(name, qty, total) for _, name, qty, total in items],
        "meals": s.execute(rows.add_columns(Meal.name_en).join(Meal, Meal.id == Order.meal_id)
                           .group_by(Meal.id).order_by(Meal.id)).all(),
        "days": s.execute(rows.add_columns(Order.day).group_by(Order.day).order_by(Order.day)).all(),
        "fees": s.scalar(select(func.coalesce(func.sum(Order.delivery_fee), 0)).where(here)),
        "orders": s.scalar(select(func.count(Order.id)).where(here)),
        "undone": s.scalar(select(func.coalesce(func.sum(Entry.amount), 0)).where(
            Entry.kind == "reversal", Entry.method.is_(None), Entry.at >= _span(first, last)[0],
            Entry.at < _span(first, last)[1])),
    }


def collections(s, first, last):
    """[(who, cash, UPI)] for money received and returned on these days."""
    start, end = _span(first, last)
    who = case((Entry.kind == "refund", "Refunds"), (Entry.kind == "reversal", "Corrections"),
               (Entry.staff_id.is_(None), "Outside riders"), else_=Staff.name)
    group = case((Entry.kind == "refund", 2), (Entry.kind == "reversal", 3), (Entry.staff_id.is_(None), 1), else_=0)
    person = case((Entry.kind.in_(("refund", "reversal")), None), else_=Entry.staff_id)

    def of(method):
        return func.coalesce(func.sum(case((Entry.method == method, Entry.amount), else_=0)), 0)
    rows = select(func.max(who), of("cash"), of("upi")).outerjoin(Staff, Staff.id == Entry.staff_id).where(
        Entry.method.is_not(None), Entry.at >= start, Entry.at < end)
    return s.execute(rows.group_by(group, person).order_by(group, func.max(who))).all()


def late_ids(s):
    """Deliveries not handed over within the owner's limit after the meal's cut-off."""
    limit = timedelta(minutes=int(get_settings(s)["late_minutes"]))
    found = s.scalars(select(Order).where(OPEN_DELIVERY, Order.day <= db.now().date())).all()
    return {o.id for o in found if db.now() > cutoff(o.day, o.meal) + limit}


def today_by_meal(s):
    """{meal: {status: number of orders}} for today, without cancelled orders."""
    rows = s.execute(select(Meal, Order.status, func.count()).join(Order, Order.meal_id == Meal.id).where(
        Order.day == db.now().date(), Order.status != "cancelled").group_by(Meal.id, Order.status)
        .order_by(Meal.id)).all()
    table = {}
    for meal, status, count in rows:
        table.setdefault(meal, {})[status] = count
    return table


def last_backup():
    """(time of the newest backup or None, whether that is a problem). None if backups are not set up here."""
    folder = config.backup_dir()
    if not folder:
        return None
    times = [f.stat().st_mtime for f in Path(folder).glob("amma-*.dump")]
    newest = datetime.fromtimestamp(max(times), db.IST) if times else None
    return newest, newest is None or db.now() - newest > timedelta(hours=26)
