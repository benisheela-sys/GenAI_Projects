"""Owner pages: menu, delivery fees, meal times and settings, staff."""
from datetime import date

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select

from ..auth import allow, set_cookie
from ..db import get_session
from .. import db, reports
from ..models import ROLES, Entry, FeeBand, Meal, MenuItem, Order, Staff, get_settings
from ..rules import ledger, setup
from .counter import customer_page, money_figures
from ..web import page, remember, save

router = APIRouter(prefix="/owner", dependencies=[Depends(remember)])
owner = allow()  # the owner only


@router.get("")
def dashboard(request: Request, me=Depends(owner), s=Depends(get_session)):
    today = db.now().date()
    money = reports.collections(s, today, today)
    waiting = s.scalars(select(Order).where(Order.status == "received", Order.delivery_fee.is_(None))).all()
    late = s.scalars(select(Order).where(Order.id.in_(reports.late_ids(s))).order_by(Order.day, Order.number)).all()
    return page(request, "dashboard.html", me, meals=reports.today_by_meal(s), waiting=waiting, late=late,
                sales=reports.sales(s, today, today), cash=sum(r[1] for r in money), upi=sum(r[2] for r in money),
                backup=reports.last_backup(), today=today, **money_figures(s))


@router.get("/reports")
def report(request: Request, first: str = "", last: str = "", me=Depends(owner), s=Depends(get_session)):
    today, error = db.now().date(), None
    try:
        start = date.fromisoformat(first) if first else today.replace(day=1)
        end = date.fromisoformat(last) if last else today
        if not 0 <= (end - start).days <= 366 or start.year < 2000 or end.year > 2100:
            raise ValueError
    except ValueError:
        start, end, error = today.replace(day=1), today, "err_dates"
    return page(request, "reports.html", me, error=error, first=start, last=end, sales=reports.sales(s, start, end),
                money=reports.collections(s, start, end))


def _meals(s):
    return s.scalars(select(Meal).order_by(Meal.id)).all()


@router.get("/menu")
def menu(request: Request, me=Depends(owner), s=Depends(get_session), error=None):
    items = s.scalars(select(MenuItem).order_by(MenuItem.name_en)).all()
    return page(request, "owner_menu.html", me, error=error, items=items, meals=_meals(s))


@router.post("/menu")
@router.post("/menu/{item_id}")
def menu_save(request: Request, item_id: int | None = None, name_en: str = Form(""), name_ta: str = Form(""),
              price: str = Form(""), meal: list[int] = Form([]), me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: setup.save_item(s, item_id, name_en=name_en, name_ta=name_ta, price=price, meal_ids=meal),
                "/owner/menu", lambda code: menu(request, me, s, code))


@router.post("/menu/{item_id}/available")
def menu_available(request: Request, item_id: int, available: str = Form(""), me=Depends(owner),
                   s=Depends(get_session)):
    return save(s, lambda: setup.set_available(s, item_id, available == "1"),
                "/owner/menu", lambda code: menu(request, me, s, code))


@router.get("/fees")
def fees(request: Request, me=Depends(owner), s=Depends(get_session), error=None):
    bands = s.scalars(select(FeeBand).order_by(FeeBand.up_to_km)).all()
    return page(request, "owner_fees.html", me, error=error, bands=bands)


@router.post("/fees")
@router.post("/fees/{band_id}")
def fees_save(request: Request, band_id: int | None = None, label: str = Form(""), up_to_km: str = Form(""),
              fee: str = Form(""), me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: setup.save_band(s, band_id, label=label, up_to_km=up_to_km, fee=fee),
                "/owner/fees", lambda code: fees(request, me, s, code))


@router.post("/fees/{band_id}/remove")
def fees_remove(request: Request, band_id: int, me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: setup.remove_band(s, band_id), "/owner/fees", lambda code: fees(request, me, s, code))


@router.get("/settings")
def settings(request: Request, me=Depends(owner), s=Depends(get_session), error=None):
    return page(request, "owner_settings.html", me, error=error,
                meals=_meals(s), settings=get_settings(s))


@router.post("/settings")
def settings_save(request: Request, upi_id: str = Form(""), upi_name: str = Form(""), low_balance: str = Form(""),
                  late_minutes: str = Form(""),
                  me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: setup.save_settings(s, upi_id=upi_id, upi_name=upi_name, low_balance=low_balance,
                                               late_minutes=late_minutes),
                "/owner/settings", lambda code: settings(request, me, s, code))


@router.post("/meals/{meal_id}")
def meal_save(request: Request, meal_id: int, cutoff: str = Form(""), active: str = Form(""),
              me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: setup.save_meal(s, meal_id, cutoff=cutoff, active=active == "1"),
                "/owner/settings", lambda code: settings(request, me, s, code))


@router.get("/staff")
def staff(request: Request, me=Depends(owner), s=Depends(get_session), error=None):
    people = s.scalars(select(Staff).order_by(Staff.active.desc(), Staff.name)).all()
    return page(request, "owner_staff.html", me, error=error, people=people, roles=ROLES)


@router.post("/staff")
def staff_add(request: Request, name: str = Form(""), login: str = Form(""), password: str = Form(""),
              role: str = Form(""), me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: setup.add_staff(s, name=name, login=login, password=password, role=role),
                "/owner/staff", lambda code: staff(request, me, s, code))


@router.post("/staff/{staff_id}")
def staff_edit(request: Request, staff_id: int, name: str = Form(""), password: str = Form(""), role: str = Form(""),
               active: str = Form(""), me=Depends(owner), s=Depends(get_session)):
    response = save(s, lambda: setup.edit_staff(s, me, staff_id, name=name, role=role, active=active == "1",
                                                password=password),
                    "/owner/staff", lambda code: staff(request, me, s, code))
    if staff_id == me.id and response.status_code == 303:
        set_cookie(response, me, request.url.scheme == "https")  # a new password would sign the owner out
    return response


# ---------- Money corrections, for the owner only ----------

@router.post("/customers/{customer_id}/refund")
def refund(request: Request, customer_id: int, amount: str = Form(""), method: str = Form(""), note: str = Form(""),
           request_key: str = Form(""), me=Depends(owner), s=Depends(get_session)):
    return save(s, lambda: ledger.refund(s, me, customer_id, amount=amount, method=method, note=note,
                                         request_key=request_key),
                f"/counter/customers/{customer_id}", lambda code: customer_page(request, customer_id, me, s, code))


@router.post("/ledger/{entry_id}/undo")
def undo(request: Request, entry_id: int, note: str = Form(""), me=Depends(owner), s=Depends(get_session)):
    customer_id = s.scalar(select(Entry.customer_id).where(Entry.id == entry_id)) if entry_id < 2**31 else 0
    return save(s, lambda: ledger.reverse(s, me, entry_id, note=note), f"/counter/customers/{customer_id}",
                lambda code: customer_page(request, customer_id or 0, me, s, code))
