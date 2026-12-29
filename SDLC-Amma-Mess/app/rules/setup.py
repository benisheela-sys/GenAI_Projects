"""Changes to staff, menu, meals, delivery fees and settings. Callers commit."""
import re
from datetime import time
from decimal import Decimal

from sqlalchemy import select

from ..auth import check_password, hash_password
from ..models import ROLES, Customer, FeeBand, Meal, MenuItem, Setting, Staff
from .common import RuleError, clean_text, load, whole


def _password(raw):
    if not 8 <= len(raw) <= 200:
        raise RuleError("err_password")
    return hash_password(raw)


def add_staff(s, *, name, login, password, role):
    name = clean_text(name, 60, "err_name")
    login = login.strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]{3,30}", login):
        raise RuleError("err_login")
    if role not in ROLES:
        raise RuleError("err_role")
    if s.scalar(select(Staff.id).where(Staff.login == login)):
        raise RuleError("err_login_used")
    person = Staff(name=name, login=login, role=role, password_hash=_password(password))
    s.add(person)
    return person


def edit_staff(s, by, staff_id, *, name, role, active, password=""):
    """An owner cannot demote or switch off themselves, so one owner always remains."""
    person = load(s, Staff, staff_id)
    if role not in ROLES:
        raise RuleError("err_role")
    if person.id == by.id and (role != person.role or not active):
        raise RuleError("err_self")
    name = clean_text(name, 60, "err_name")
    if password:
        person.password_hash = _password(password)
    person.name, person.role, person.active = name, role, active


def change_own_password(s, person, old, new):
    if not check_password(old, person.password_hash):
        raise RuleError("err_old_password")
    person.password_hash = _password(new)


def save_item(s, item_id, *, name_en, name_ta, price, meal_ids):
    name_en, name_ta = clean_text(name_en, 60, "err_item"), clean_text(name_ta, 60, "err_item")
    price = whole(price, 1, 10_000, "err_item")
    meals = s.scalars(select(Meal).where(Meal.id.in_(meal_ids))).all() if meal_ids else []
    if not meals or len(meals) != len(set(meal_ids)):
        raise RuleError("err_item_meals")
    item = load(s, MenuItem, item_id) if item_id is not None else MenuItem()
    item.name_en, item.name_ta, item.price, item.meals = name_en, name_ta, price, list(meals)
    s.add(item)
    return item


def set_available(s, item_id, available):
    load(s, MenuItem, item_id).available = available


def save_band(s, band_id, *, label, up_to_km, fee):
    label = clean_text(label, 40, "err_band")
    if not re.fullmatch(r"[0-5](\.[0-9])?", up_to_km.strip()):
        raise RuleError("err_band")
    km = Decimal(up_to_km.strip())
    if not 0 < km <= 5:
        raise RuleError("err_band")
    fee = whole(fee, 0, 1_000, "err_band")
    if s.scalar(select(FeeBand.id).where(FeeBand.up_to_km == km, FeeBand.id != (band_id or 0))):
        raise RuleError("err_band_used")
    band = load(s, FeeBand, band_id) if band_id is not None else FeeBand()
    band.label, band.up_to_km, band.fee = label, km, fee
    s.add(band)
    return band


def remove_band(s, band_id):
    band = load(s, FeeBand, band_id)
    if s.scalar(select(Customer.id).where(Customer.band_id == band.id).limit(1)):
        raise RuleError("err_band_in_use")
    s.delete(band)


def save_meal(s, meal_id, *, cutoff, active):
    meal = load(s, Meal, meal_id)
    if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", cutoff):
        raise RuleError("err_cutoff")
    meal.cutoff, meal.active = time.fromisoformat(cutoff), active


def save_settings(s, *, upi_id, upi_name, low_balance, late_minutes):
    upi_id, upi_name = upi_id.strip(), " ".join(upi_name.split())[:100]
    if upi_id and not re.fullmatch(r"[A-Za-z0-9._-]{2,100}@[A-Za-z0-9.-]{2,60}", upi_id):
        raise RuleError("err_upi")
    level = whole(low_balance, 0, 10_000, "err_settings")
    late = whole(late_minutes, 15, 600, "err_late_minutes")
    for key, value in {"upi_id": upi_id, "upi_name": upi_name, "low_balance": str(level),
                       "late_minutes": str(late)}.items():
        s.merge(Setting(key=key, value=value))
