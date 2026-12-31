import re
import secrets
from datetime import time

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..models import Business, User, WorkingHours
from ..schemas import Login, Register
from ..security import create_token, current_user, hash_password, verify_password

router = APIRouter(tags=["auth"])

# These would clash with pages of the frontend.
RESERVED = {"login", "register", "dashboard", "assets", "api"}


def make_slug(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50] or "business"
    taken = base in RESERVED or db.scalar(select(Business.id).where(Business.slug == base))
    return f"{base}-{secrets.token_hex(2)}" if taken else base


def session_payload(user: User) -> dict:
    b = user.business
    return {
        "token": create_token(user),
        "business": {"name": b.name, "slug": b.slug, "phone": b.phone, "plan": b.plan},
    }


@router.post("/auth/register", status_code=201)
def register(data: Register, db: Session = Depends(get_db)):
    email_used = ApiError(409, "EMAIL_USED", "This email already has an account. Log in instead.")
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise email_used
    business = Business(name=data.business_name, phone=data.phone,
                        slug=make_slug(db, data.business_name))
    user = User(business=business, email=data.email, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.flush()
        # Open Monday to Saturday, 10 to 7, until the owner changes it.
        db.add_all(WorkingHours(business_id=business.id, weekday=d,
                                open_time=time(10), close_time=time(19)) for d in range(6))
        db.commit()
    except IntegrityError:  # two sign-ups at the same instant
        db.rollback()
        if db.scalar(select(User.id).where(User.email == data.email)):
            raise email_used
        raise ApiError(409, "TRY_AGAIN", "Could not create the account. Please try again.")
    return session_payload(user)


@router.post("/auth/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or not verify_password(data.password, user.password_hash):
        raise ApiError(401, "BAD_LOGIN", "Email or password is wrong.")
    return session_payload(user)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return session_payload(user)["business"]
