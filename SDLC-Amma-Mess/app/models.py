"""Database tables. Every change needs an Alembic migration."""
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (CheckConstraint, Column, DateTime, ForeignKey, Index, Numeric, Table, UniqueConstraint,
                        select)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ROLES = ("owner", "counter", "kitchen", "rider")


class Base(DeclarativeBase):
    pass


class Staff(Base):
    __tablename__ = "staff"
    __table_args__ = (CheckConstraint("role IN ('owner', 'counter', 'kitchen', 'rider')", name="staff_role"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    login: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]
    active: Mapped[bool] = mapped_column(default=True)


menu_item_meals = Table(
    "menu_item_meals", Base.metadata,
    Column("item_id", ForeignKey("menu_items.id"), primary_key=True),
    Column("meal_id", ForeignKey("meals.id"), primary_key=True),
)


class Meal(Base):
    __tablename__ = "meals"
    id: Mapped[int] = mapped_column(primary_key=True)  # also the order in the day
    name_en: Mapped[str]
    name_ta: Mapped[str]
    cutoff: Mapped[time]
    active: Mapped[bool] = mapped_column(default=True)


class MenuItem(Base):
    __tablename__ = "menu_items"
    __table_args__ = (CheckConstraint("price > 0", name="menu_item_price"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name_en: Mapped[str]
    name_ta: Mapped[str]
    price: Mapped[int]  # whole rupees
    available: Mapped[bool] = mapped_column(default=True)
    meals: Mapped[list[Meal]] = relationship(secondary=menu_item_meals, order_by=Meal.id)


class FeeBand(Base):
    __tablename__ = "fee_bands"
    __table_args__ = (CheckConstraint("up_to_km > 0 AND up_to_km <= 5", name="fee_band_km"),
                      CheckConstraint("fee >= 0", name="fee_band_fee"))
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str]
    up_to_km: Mapped[Decimal] = mapped_column(Numeric(2, 1), unique=True)
    fee: Mapped[int]  # whole rupees


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str]


def get_settings(s):
    defaults = {"upi_id": "", "upi_name": "", "low_balance": "200", "late_minutes": "120"}
    return defaults | {row.key: row.value for row in s.scalars(select(Setting))}


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (CheckConstraint("pay_type IN ('handover', 'advance')", name="customer_pay_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    phone: Mapped[str] = mapped_column(unique=True)
    address: Mapped[str] = mapped_column(default="")
    pay_type: Mapped[str]
    band_id: Mapped[int | None] = mapped_column(ForeignKey("fee_bands.id"))
    active: Mapped[bool] = mapped_column(default=True)
    band: Mapped[FeeBand | None] = relationship()


class CashCheck(Base):
    """Cash a rider handed over, compared with what they collected."""
    __tablename__ = "cash_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    expected: Mapped[int]
    counted: Mapped[int]
    note: Mapped[str] = mapped_column(default="")
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    staff: Mapped[Staff] = relationship()


class Run(Base):
    """One delivery round: a staff rider, or an outside rider with a private link."""
    __tablename__ = "delivery_runs"
    __table_args__ = (CheckConstraint("(rider_id IS NULL) = (outside_name <> '')", name="run_who"),
                      Index("run_day", "day"))
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date]
    rider_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"))
    outside_name: Mapped[str] = mapped_column(default="")
    token: Mapped[str | None] = mapped_column(unique=True)
    check_id: Mapped[int | None] = mapped_column(ForeignKey("cash_checks.id"))
    rider: Mapped[Staff | None] = relationship()

    @property
    def name(self):
        return self.rider.name if self.rider else self.outside_name


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("handover IN ('pickup', 'delivery')", name="order_handover"),
        CheckConstraint("status IN ('received', 'cooking', 'ready', 'picked_up', 'delivered', 'cancelled')",
                        name="order_status"),
        CheckConstraint("delivery_fee >= 0", name="order_fee"),
        CheckConstraint("pay_method IN ('handover', 'advance')", name="order_pay_method"),
        UniqueConstraint("day", "number", name="order_day_number"),
        Index("order_customer", "customer_id"), Index("order_run", "run_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date]    # the day the food is for
    number: Mapped[int]  # starts again each day; written on the packet
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    meal_id: Mapped[int] = mapped_column(ForeignKey("meals.id"))
    handover: Mapped[str]
    address: Mapped[str] = mapped_column(default="")
    delivery_fee: Mapped[int | None]  # empty while a delivery waits for the customer's distance band
    status: Mapped[str] = mapped_column(default="received")
    pay_method: Mapped[str] = mapped_column(default="handover")
    late_reason: Mapped[str] = mapped_column(default="")
    charged: Mapped[bool] = mapped_column(default=False)  # cancelled, but must still be paid
    request_key: Mapped[str] = mapped_column(unique=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("delivery_runs.id", name="order_run_fk"))
    run: Mapped[Run | None] = relationship()
    customer: Mapped[Customer] = relationship()
    meal: Mapped[Meal] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(order_by="OrderItem.item_id", cascade="all, delete-orphan")
    events: Mapped[list["OrderEvent"]] = relationship(order_by="OrderEvent.id")

    @property
    def waiting(self):
        return self.status == "received" and self.delivery_fee is None

    @property
    def finished(self):
        """The customer has the food."""
        return self.status == "delivered" or (self.status == "picked_up" and self.handover == "pickup")

    @property
    def total(self):
        return sum(i.price * i.qty for i in self.items) + (self.delivery_fee or 0)


class OrderItem(Base):
    """Names and price are copied, so later menu changes do not alter old orders."""
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("qty > 0", name="order_item_qty"),)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), primary_key=True)
    name_en: Mapped[str]
    name_ta: Mapped[str]
    price: Mapped[int]
    qty: Mapped[int]


class OrderEvent(Base):
    __tablename__ = "order_events"
    __table_args__ = (Index("order_event_order", "order_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    what: Mapped[str]  # a status, or "changed"
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    staff: Mapped[Staff | None] = relationship()


class Entry(Base):
    """One line in a customer's account. Money for the customer is positive, charges are negative.

    The balance is the sum of the lines. The database refuses to change or delete a line.
    """
    __tablename__ = "ledger"
    __table_args__ = (
        CheckConstraint("kind IN ('charge', 'return', 'payment', 'topup', 'refund', 'reversal')", name="ledger_kind"),
        CheckConstraint("method IN ('cash', 'upi')", name="ledger_method"),
        CheckConstraint("amount <> 0", name="ledger_amount"),
        Index("ledger_customer", "customer_id"), Index("ledger_order", "order_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    kind: Mapped[str]
    amount: Mapped[int]  # whole rupees
    method: Mapped[str | None]
    note: Mapped[str] = mapped_column(default="")
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("ledger.id"), unique=True)
    request_key: Mapped[str | None] = mapped_column(unique=True)
    order: Mapped[Order | None] = relationship()
    staff: Mapped[Staff | None] = relationship()
