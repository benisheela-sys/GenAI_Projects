import re
from datetime import datetime, time
from typing import Annotated, Literal

from pydantic import (
    AfterValidator, AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, StringConstraints,
    model_validator,
)


def _phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("enter a 10-digit Indian mobile number")
    return digits


def _password(value: str) -> str:
    if len(value.encode()) > 72:  # bcrypt's limit
        raise ValueError("use at most 72 characters")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Phone = Annotated[str, AfterValidator(_phone)]
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class Register(BaseModel):
    business_name: Name
    phone: Phone
    email: Email
    password: Annotated[str, Field(min_length=8), AfterValidator(_password)]


class Login(BaseModel):
    email: Email
    password: str


class ServiceIn(BaseModel):
    name: Name
    duration_min: int = Field(ge=5, le=480)
    price: int = Field(ge=0, le=1_000_000)


class ServiceOut(ServiceIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class HoursRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    weekday: int = Field(ge=0, le=6)
    open_time: time
    close_time: time

    @model_validator(mode="after")
    def opens_before_closing(self):
        if self.open_time >= self.close_time:
            raise ValueError("closing time must be after opening time")
        return self


class BookingIn(BaseModel):
    service_id: int
    start_time: AwareDatetime
    name: Name
    phone: Phone
    email: Email | None = None  # only used to send the confirmation


class BookingOut(BaseModel):
    booking_id: str
    service: str
    start_time: datetime
    end_time: datetime
    status: str
    message: str
    whatsapp_url: str


class StatusIn(BaseModel):
    status: Literal["booked", "completed", "cancelled", "no_show"]


class AppointmentOut(BaseModel):
    id: int
    booking_id: str
    customer: str
    phone: str
    service: str
    price: int
    start_time: datetime
    end_time: datetime
    status: str
    whatsapp_url: str
