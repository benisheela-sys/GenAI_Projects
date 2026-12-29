"""Rider page: for staff riders after sign-in, and for outside riders through a private link."""
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from .. import db
from ..auth import allow
from ..db import get_session
from ..models import Customer, FeeBand, Order, Run
from ..rules import delivery, orders
from ..web import page, remember, save

router = APIRouter(dependencies=[Depends(remember)])
rider = allow("rider")


def _show(request, s, here, *mine, me=None, name="", error=None):
    """Only open orders of this rider reach the page. Delivered ones disappear."""
    found = s.scalars(select(Order).join(Run, Run.id == Order.run_id).join(Customer, Customer.id == Order.customer_id)
                      .outerjoin(FeeBand, FeeBand.id == Customer.band_id)
                      .options(selectinload(Order.items), selectinload(Order.customer), selectinload(Order.meal))
                      .where(*mine, or_(Order.status.in_(("cooking", "ready", "picked_up")),
                                        (Order.status == "cancelled") & (Run.day == db.now().date())))
                      .order_by(FeeBand.up_to_km, Order.number)).all()
    groups = [("To deliver", [o for o in found if o.status == "picked_up"]),
              ("Ready to pick up", [o for o in found if o.status == "ready"]),
              ("Still cooking", [o for o in found if o.status == "cooking"])]
    return page(request, "rider.html", me, error=error, here=here, who=name, groups=groups,
                cancelled=[o.number for o in found if o.status == "cancelled"], needs_payment=orders.needs_payment,
                cash=sum(delivery.cash_by_run(s, *mine).values()))


@router.get("/rider")
def rider_page(request: Request, me=Depends(rider), s=Depends(get_session), error=None):
    return _show(request, s, "/rider", Run.rider_id == me.id, me=me, name=me.name, error=error)


@router.post("/rider/orders/{order_id}")
def rider_step(request: Request, order_id: int, seen: str = Form(""), paid: str = Form(""), me=Depends(rider),
               s=Depends(get_session)):
    return save(s, lambda: delivery.rider_step(s, order_id, seen=seen, paid=paid, rider=me), "/rider",
                lambda code: rider_page(request, me, s, code))


def outside(token: str, s=Depends(get_session)):
    run = delivery.run_for_link(s, token)
    if run is None:
        raise HTTPException(404)
    return run


@router.get("/r/{token}")
def outside_page(request: Request, token: str, run=Depends(outside), s=Depends(get_session), error=None):
    return _show(request, s, f"/r/{token}", Run.id == run.id, name=run.name, error=error)


@router.post("/r/{token}/orders/{order_id}")
def outside_step(request: Request, token: str, order_id: int, seen: str = Form(""), paid: str = Form(""),
                 run=Depends(outside), s=Depends(get_session)):
    return save(s, lambda: delivery.rider_step(s, order_id, seen=seen, paid=paid, run=run), f"/r/{token}",
                lambda code: outside_page(request, token, run, s, code))
