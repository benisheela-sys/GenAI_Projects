"""Kitchen screen. Templates get plain numbers and item names only: no names, phones, addresses or money."""
from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..auth import allow
from ..db import get_session
from ..models import Order
from ..rules import orders
from ..web import page, remember, save

router = APIRouter(prefix="/kitchen", dependencies=[Depends(remember)])
kitchen = allow("kitchen")


def totals(found):
    """[(English name, Tamil name, quantity)], largest first."""
    count = {}
    for order in found:
        for i in order.items:
            en, ta, qty = count.get(i.item_id, (i.name_en, i.name_ta, 0))
            count[i.item_id] = (en, ta, qty + i.qty)
    return sorted(count.values(), key=lambda row: (-row[2], row[0]))


@router.get("")
def screen(request: Request, slot: str = "", me=Depends(kitchen), s=Depends(get_session), error=None):
    choices = orders.slots(s)
    closed = [c for c in choices if c.closed]
    where = next((c for c in choices if c.key == slot), None) or (closed or choices or [None])[-1 if closed else 0]
    found = s.scalars(select(Order).options(selectinload(Order.items)).where(
        Order.day == where.day, Order.meal_id == where.meal.id, Order.status != "cancelled")
        .order_by(Order.number)).all() if where else []
    waiting = [o for o in found if o.waiting]
    going = [o for o in found if not o.waiting]
    new = [o for o in going if o.status == "received"]
    pack = [{"id": o.id, "number": o.number, "delivery": o.handover == "delivery",
             "items": [(i.name_en, i.name_ta, i.qty) for i in o.items]} for o in going if o.status == "cooking"]
    return page(request, "kitchen.html", me, error=error, slots=choices, where=where, totals=totals(going),
                orders=len(going), waiting=len(waiting), new=len(new), new_totals=totals(new), pack=pack,
                ready=len([o for o in going if o.status not in ("received", "cooking")]))


@router.post("/start")
def start(request: Request, slot: str = Form(""), me=Depends(kitchen), s=Depends(get_session)):
    return save(s, lambda: orders.start_cooking(s, me, slot), f"/kitchen?slot={slot}",
                lambda code: screen(request, slot, me, s, code))


@router.post("/orders/{order_id}/ready")
def ready(request: Request, order_id: int, slot: str = Form(""), me=Depends(kitchen), s=Depends(get_session)):
    return save(s, lambda: orders.advance(s, me, order_id, seen="cooking"), f"/kitchen?slot={slot[:20]}",
                lambda code: screen(request, slot, me, s, code))
