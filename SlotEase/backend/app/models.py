from datetime import datetime, time

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, String, Time, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

NOT_CANCELLED = text("status <> 'cancelled'")


class Business(Base):
    __tablename__ = "businesses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    phone: Mapped[str] = mapped_column(String(10))
    plan: Mapped[str] = mapped_column(String(20), default="trial")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="owner")
    business: Mapped[Business] = relationship()


class Service(Base):
    __tablename__ = "services"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    duration_min: Mapped[int]
    price: Mapped[int]  # whole rupees
    # Deleting a service hides it, so past appointments keep their service name.
    active: Mapped[bool] = mapped_column(default=True)


class WorkingHours(Base):
    """One row per open day. A weekday with no row is closed. 0 = Monday, 6 = Sunday."""
    __tablename__ = "working_hours"
    __table_args__ = (
        UniqueConstraint("business_id", "weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6"),
        CheckConstraint("open_time < close_time"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    weekday: Mapped[int]
    open_time: Mapped[time] = mapped_column(Time)
    close_time: Mapped[time] = mapped_column(Time)


class Customer(Base):
    __tablename__ = "customers"
    # Name is part of the rule because families often share one phone number.
    __table_args__ = (UniqueConstraint("business_id", "phone", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(10))


class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), default="booked")
    # Price on the day of booking, so later price changes do not rewrite old revenue.
    price: Mapped[int]
    service: Mapped[Service] = relationship()
    customer: Mapped[Customer] = relationship()

    __table_args__ = (
        CheckConstraint("status IN ('booked','completed','cancelled','no_show')"),
        CheckConstraint("start_time < end_time"),
        # Rule 1: one live booking per start time. Cancelled rows are ignored,
        # otherwise a cancelled slot could never be booked again.
        Index("uq_appointment_slot", "business_id", "start_time", unique=True,
              postgresql_where=NOT_CANCELLED),
        # Rule 2: no overlaps either. Without it, a 45-minute visit at 10:00 and
        # another at 10:15 would both be accepted, as their start times differ.
        ExcludeConstraint(
            ("business_id", "="),
            (func.tstzrange(text("start_time"), text("end_time")), "&&"),
            name="ex_appointment_overlap", using="gist", where=NOT_CANCELLED,
        ),
    )

    @property
    def reference(self) -> str:
        from .slots import local
        return f"APT-{local(self.start_time):%Y%m%d}-{self.id:04d}"
