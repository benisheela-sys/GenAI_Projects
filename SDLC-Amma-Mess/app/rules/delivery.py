"""Rounds for riders, and checking their cash. Callers commit."""
import secrets

from sqlalchemy import func, select

from .. import db
from ..models import CashCheck, Entry, Order, Run, Staff
from . import orders
from .common import RuleError, clean_text, load, whole


def assign(s, by, order_ids, *, to, outside_name=""):
    """Give orders to a rider. to is "staff:<id>", "round:<id>" for an open outside round, or "outside"."""
    if not order_ids:
        raise RuleError("err_no_orders")
    kind, _, ref = to.partition(":")
    ref = int(ref) if ref.isascii() and ref.isdigit() and len(ref) < 10 else 0
    today = db.now().date()
    if kind == "staff":
        rider = s.get(Staff, ref)
        if not (rider and rider.active and rider.role == "rider"):
            raise RuleError("err_rider")
        run = Run(day=today, rider_id=rider.id)
    elif kind == "round":
        run = load(s, Run, ref)
        if not run.token or run.day != today or run.check_id:
            raise RuleError("err_rider")
    elif kind == "outside":
        run = Run(day=today, outside_name=clean_text(outside_name, 60, "err_outside"), token=secrets.token_urlsafe(32))
    else:
        raise RuleError("err_rider")
    found = s.scalars(select(Order).where(Order.id.in_(order_ids)).order_by(Order.id).with_for_update()
                      .execution_options(populate_existing=True)).all()
    if len(found) != len(set(order_ids)) or any(
            o.handover != "delivery" or o.status not in ("cooking", "ready") or o.run_id for o in found):
        raise RuleError("err_assigned")
    s.add(run)
    s.flush()
    for order in found:
        order.run_id = run.id
    return run


def unassign(s, order_id):
    order = load(s, Order, order_id)
    if not order.run_id or order.status not in ("cooking", "ready"):
        raise RuleError("err_with_rider")
    order.run_id = None


def stop_link(s, run_id):
    load(s, Run, run_id).token = None


def run_for_link(s, token):
    """The outside rider's round, or None if the link is wrong, stopped or from an earlier day."""
    run = s.scalar(select(Run).where(Run.token == token)) if 20 < len(token) < 100 else None
    return run if run and run.day == db.now().date() else None


def rider_step(s, order_id, *, seen, paid, rider=None, run=None):
    """A rider moves one of their own orders."""
    if seen not in ("ready", "picked_up"):
        raise RuleError("err_stale")
    order = orders.advance(s, rider, order_id, seen=seen, paid=paid)
    mine = order.run and (order.run_id == run.id if run else order.run.rider_id == rider.id)
    if not mine:  # checked after the order is locked; the refusal undoes the step
        raise RuleError("err_not_yours")
    return order


# ---------- Cash ----------

def cash_by_run(s, *where):
    """{round id: cash collected} for rounds that are not checked yet."""
    return dict(s.execute(select(Order.run_id, func.sum(Entry.amount)).join(Entry, Entry.order_id == Order.id)
                          .join(Run, Run.id == Order.run_id)
                          .where(Run.check_id.is_(None), Entry.method == "cash",
                                 Entry.kind.in_(("payment", "reversal")), *where).group_by(Order.run_id)).all())


def _open_runs(s, run_ids):
    return set(s.scalars(select(Order.run_id).where(
        Order.run_id.in_(run_ids), Order.status.in_(("cooking", "ready", "picked_up")))))


def cash_waiting(s):
    """[(name, round ids that are finished, their cash, number of rounds still out)] for each rider."""
    cash = {run_id: total for run_id, total in cash_by_run(s).items() if total}
    runs = s.scalars(select(Run).where(Run.id.in_(cash)).order_by(Run.id)).all()
    still_out, people = _open_runs(s, cash), {}
    for run in runs:
        person = people.setdefault(("staff", run.rider_id) if run.rider_id else ("run", run.id), [run.name, [], 0, 0])
        if run.id in still_out:
            person[3] += 1
        else:
            person[1].append(run.id)
            person[2] += cash[run.id]
    return list(people.values())


def check_cash(s, by, run_ids, *, expected, counted, note):
    """Record the cash a rider hands over. expected is what the counter saw on the screen."""
    runs = s.scalars(select(Run).where(Run.id.in_(run_ids)).order_by(Run.id).with_for_update()
                     .execution_options(populate_existing=True)).all()
    if (not runs or len(runs) != len(set(run_ids)) or any(r.check_id for r in runs) or _open_runs(s, run_ids)
            or len({r.rider_id or -r.id for r in runs}) != 1):
        raise RuleError("err_cash_stale")
    total = sum(cash_by_run(s, Order.run_id.in_(run_ids)).values())
    if str(total) != expected:
        raise RuleError("err_cash_stale")
    counted = whole(counted, 0, 200_000, "err_counted")
    note = clean_text(note, 120, "err_cash_note") if counted != total or note.strip() else ""
    check = CashCheck(name=runs[0].name, expected=total, counted=counted, note=note, staff_id=by.id, at=db.now())
    s.add(check)
    s.flush()
    for run in runs:
        run.check_id = check.id
    return check
