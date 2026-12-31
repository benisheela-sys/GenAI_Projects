"""Owner routes. Every query below filters by business_id taken from the login token."""
import calendar
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..errors import ApiError, slot_taken
from ..models import Appointment, Business, Service, WorkingHours
from ..notify import nice_time, whatsapp_url
from ..schemas import AppointmentOut, HoursRow, ServiceIn, ServiceOut, StatusIn
from ..security import current_business_id
from ..slots import day_bounds, local, now

router = APIRouter(tags=["owner dashboard"])
Tenant = Depends(current_business_id)


def to_out(a: Appointment, business_name: str) -> AppointmentOut:
    text = (f"Hi {a.customer.name}, this is {business_name}. Your {a.service.name} appointment "
            f"is on {nice_time(a.start_time)}. Reference {a.reference}.")
    return AppointmentOut(
        id=a.id, booking_id=a.reference, customer=a.customer.name, phone=a.customer.phone,
        service=a.service.name, price=a.price, start_time=local(a.start_time),
        end_time=local(a.end_time), status=a.status,
        whatsapp_url=whatsapp_url(a.customer.phone, text))


@router.get("/appointments", response_model=list[AppointmentOut])
def list_appointments(date: date, days: int = Query(1, ge=1, le=31),
                      business_id: int = Tenant, db: Session = Depends(get_db)):
    """One day by default; days=7 gives the weekly calendar."""
    start = day_bounds(date)[0]
    end = day_bounds(date + timedelta(days=days - 1))[1]
    rows = db.scalars(
        select(Appointment)
        .where(Appointment.business_id == business_id,
               Appointment.start_time >= start, Appointment.start_time < end)
        .options(joinedload(Appointment.customer), joinedload(Appointment.service))
        .order_by(Appointment.start_time, Appointment.id)).all()
    name = db.get(Business, business_id).name
    return [to_out(a, name) for a in rows]


@router.patch("/appointments/{appointment_id}", response_model=AppointmentOut)
def set_status(appointment_id: int, data: StatusIn,
               business_id: int = Tenant, db: Session = Depends(get_db)):
    a = db.scalar(select(Appointment).where(
        Appointment.id == appointment_id, Appointment.business_id == business_id))
    if a is None:
        raise ApiError(404, "NOT_FOUND", "Appointment not found.")
    a.status = data.status
    try:
        db.commit()
    except IntegrityError:  # un-cancelling after someone else took the slot
        db.rollback()
        raise slot_taken()
    return to_out(a, db.get(Business, business_id).name)


@router.get("/services", response_model=list[ServiceOut])
def list_services(business_id: int = Tenant, db: Session = Depends(get_db)):
    return db.scalars(select(Service).where(
        Service.business_id == business_id, Service.active).order_by(Service.id)).all()


def own_service(db: Session, business_id: int, service_id: int) -> Service:
    service = db.scalar(select(Service).where(
        Service.id == service_id, Service.business_id == business_id, Service.active))
    if service is None:
        raise ApiError(404, "NOT_FOUND", "Service not found.")
    return service


@router.post("/services", status_code=201, response_model=ServiceOut)
def add_service(data: ServiceIn, business_id: int = Tenant, db: Session = Depends(get_db)):
    service = Service(business_id=business_id, **data.model_dump())
    db.add(service)
    db.commit()
    return service


@router.put("/services/{service_id}", response_model=ServiceOut)
def edit_service(service_id: int, data: ServiceIn,
                 business_id: int = Tenant, db: Session = Depends(get_db)):
    service = own_service(db, business_id, service_id)
    for key, value in data.model_dump().items():
        setattr(service, key, value)
    db.commit()
    return service


@router.delete("/services/{service_id}", status_code=204)
def remove_service(service_id: int, business_id: int = Tenant, db: Session = Depends(get_db)):
    own_service(db, business_id, service_id).active = False
    db.commit()
    return Response(status_code=204)


@router.get("/working-hours", response_model=list[HoursRow])
def get_hours(business_id: int = Tenant, db: Session = Depends(get_db)):
    return db.scalars(select(WorkingHours).where(
        WorkingHours.business_id == business_id).order_by(WorkingHours.weekday)).all()


@router.put("/working-hours", response_model=list[HoursRow])
def set_hours(rows: list[HoursRow], business_id: int = Tenant, db: Session = Depends(get_db)):
    """Send the open days only. Days left out are closed."""
    if len({r.weekday for r in rows}) != len(rows):
        raise ApiError(422, "INVALID_INPUT", "Each weekday can appear only once.")
    # Lock the business so two saves at once cannot collide.
    db.execute(select(Business.id).where(Business.id == business_id).with_for_update())
    db.execute(delete(WorkingHours).where(WorkingHours.business_id == business_id))
    db.add_all(WorkingHours(business_id=business_id, **r.model_dump()) for r in rows)
    db.commit()
    return sorted(rows, key=lambda r: r.weekday)


@router.get("/stats")
def stats(month: str | None = Query(None, pattern=r"^20\d\d-(0[1-9]|1[0-2])$"),
          business_id: int = Tenant, db: Session = Depends(get_db)):
    month = month or f"{now():%Y-%m}"
    year, number = map(int, month.split("-"))
    first = date(year, number, 1)
    last = date(year, number, calendar.monthrange(year, number)[1])
    rows = db.execute(select(Appointment.start_time, Appointment.status, Appointment.price).where(
        Appointment.business_id == business_id,
        Appointment.status != "cancelled",
        Appointment.start_time >= day_bounds(first)[0],
        Appointment.start_time < day_bounds(last)[1])).all()

    by_status = Counter(r.status for r in rows)
    weekdays = Counter(local(r.start_time).weekday() for r in rows)
    # Rate over finished visits only: a booking still to come is not yet a show or a no-show.
    finished = by_status["completed"] + by_status["no_show"]
    return {
        "month": month,
        "bookings": len(rows),
        "completed": by_status["completed"],
        "no_shows": by_status["no_show"],
        "no_show_rate": round(100 * by_status["no_show"] / finished) if finished else 0,
        "revenue_estimate": sum(r.price for r in rows if r.status != "no_show"),
        "busiest_day": calendar.day_name[weekdays.most_common(1)[0][0]] if weekdays else None,
    }
