"""Slot calculation: working hours, minus existing bookings, minus the past."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Appointment, Service, WorkingHours


def now() -> datetime:
    return datetime.now(settings.tz)


def local(moment: datetime) -> datetime:
    return moment.astimezone(settings.tz)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, settings.tz)
    return start, datetime.combine(day + timedelta(days=1), time.min, settings.tz)


def candidate_slots(
    open_at: datetime, close_at: datetime, duration: timedelta, step: timedelta
) -> list[datetime]:
    """Every start time that lets the service finish before closing."""
    slots, start = [], open_at
    while start + duration <= close_at:
        slots.append(start)
        start += step
    return slots


def offered_slots(db: Session, business_id: int, service: Service, day: date) -> list[datetime]:
    """Times the business offers on this day, before looking at bookings."""
    today = now().date()
    if not today <= day <= today + timedelta(days=settings.max_days_ahead):
        return []
    hours = db.scalar(select(WorkingHours).where(
        WorkingHours.business_id == business_id, WorkingHours.weekday == day.weekday()))
    if hours is None:
        return []
    slots = candidate_slots(
        datetime.combine(day, hours.open_time, settings.tz),
        datetime.combine(day, hours.close_time, settings.tz),
        timedelta(minutes=service.duration_min),
        timedelta(minutes=settings.slot_step_min),
    )
    return [s for s in slots if s > now()]


def free_slots(db: Session, business_id: int, service: Service, day: date) -> list[datetime]:
    day_start, day_end = day_bounds(day)
    busy = db.execute(select(Appointment.start_time, Appointment.end_time).where(
        Appointment.business_id == business_id,
        Appointment.status != "cancelled",
        Appointment.start_time < day_end,
        Appointment.end_time > day_start,
    )).all()
    length = timedelta(minutes=service.duration_min)
    return [
        s for s in offered_slots(db, business_id, service, day)
        if not any(s < b_end and s + length > b_start for b_start, b_end in busy)
    ]
