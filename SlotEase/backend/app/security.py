from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .errors import ApiError
from .models import User

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    raw = password.encode()
    return len(raw) <= 72 and bcrypt.checkpw(raw, hashed.encode())


def create_token(user: User) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_hours)
    return jwt.encode({"sub": str(user.id), "exp": expires}, settings.jwt_secret, "HS256")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    denied = ApiError(401, "NOT_LOGGED_IN", "Please log in again.")
    if credentials is None:
        raise denied
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, ["HS256"])
    except jwt.InvalidTokenError:
        raise denied
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise denied
    return user


def current_business_id(user: User = Depends(current_user)) -> int:
    """The only source of business_id for owner routes. It is never read from the request."""
    return user.business_id
