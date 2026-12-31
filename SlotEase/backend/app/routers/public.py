from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..errors import ApiError, slot_taken
from ..models import Appointment, Business, Customer, Service, User, WorkingHours
from ..notify import nice_time, send_email, whatsapp_url
from ..schemas import BookingIn, BookingOut, ServiceOut
from ..slots import free_slots, local, offered_slots

router = APIRouter(prefix="/public/{slug}", tags=["public booking page"])


def get_business(slug: str, db: Session = Depends(get_db)) -> Business:
    business = db.scalar(select(Business).where(Business.slug == slug))
    if business is None:
        raise ApiError(404, "NOT_FOUND", "No business uses this booking link.")
    return business


def get_service(db: Session, business: Business, service_id: int) -> Service:
    service = db.scalar(select(Service).where(
        Service.id == service_id, Service.business_id == business.id, Service.active))
    if service is None:
        raise ApiError(404, "NOT_FOUND", "This service is no longer offered.")
    return service


@router.get("")
def business_info(business: Business = Depends(get_business), db: Session = Depends(get_db)):
    open_days = db.scalars(select(WorkingHours.weekday).where(
        WorkingHours.business_id == business.id)).all()
    return {"name": business.name, "slug": business.slug, "phone": business.phone,
            "open_weekdays": sorted(open_days), "max_days_ahead": settings.max_days_ahead}


@router.get("/services", response_model=list[ServiceOut])
def services(business: Business = Depends(get_business), db: Session = Depends(get_db)):
    return db.scalars(select(Service).where(
        Service.business_id == business.id, Service.active).order_by(Service.id)).all()


@router.get("/slots")
def slots(service_id: int, date: date, business: Business = Depends(get_business),
          db: Session = Depends(get_db)):
    service = get_service(db, business, service_id)
    return {"date": date, "slots": free_slots(db, business.id, service, date)}


@router.post("/bookings", status_code=201, response_model=BookingOut)
def book(data: BookingIn, background: BackgroundTasks,
         business: Business = Depends(get_business), db: Session = Depends(get_db)):
    service = get_service(db, business, data.service_id)
    start = local(data.start_time)
    if start not in offered_slots(db, business.id, service, start.date()):
        raise ApiError(422, "SLOT_NOT_OFFERED", "This time is not available. Pick a listed time.")

    # Bookings for one business now queue up here until the transaction ends.
    db.execute(select(Business.id).where(Business.id == business.id).with_for_update())

    customer = db.scalar(select(Customer).where(
        Customer.business_id == business.id, Customer.phone == data.phone,
        Customer.name == data.name))
    if customer is None:
        customer = Customer(business_id=business.id, name=data.name, phone=data.phone)
        db.add(customer)
        db.flush()

    appointment = Appointment(
        business_id=business.id, service_id=service.id, customer_id=customer.id,
        start_time=start, end_time=start + timedelta(minutes=service.duration_min),
        status="booked", price=service.price)
    db.add(appointment)
    try:
        # There is no "is it free?" check first. The database rules decide.
        db.commit()
    except IntegrityError:
        db.rollback()
        raise slot_taken()

    when = nice_time(start)
    message = f"Booking confirmed at {business.name}, {when}"
    if data.email:
        background.add_task(send_email, data.email, f"Booked: {service.name}, {when}",
                            f"{message}\nService: {service.name}\nReference: "
                            f"{appointment.reference}\nTo change it, call {business.phone}.")
    owner_email = db.scalar(select(User.email).where(
        User.business_id == business.id, User.role == "owner"))
    if owner_email:
        background.add_task(send_email, owner_email, f"New booking: {when}",
                            f"{data.name} ({data.phone}) booked {service.name}, {when}.")

    return BookingOut(
        booking_id=appointment.reference, service=service.name, start_time=start,
        end_time=local(appointment.end_time), status=appointment.status, message=message,
        whatsapp_url=whatsapp_url(business.phone, f"Hi {business.name}, I booked {service.name} "
                                  f"for {when}. Reference {appointment.reference}. - {data.name}"))
