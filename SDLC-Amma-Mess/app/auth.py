"""Staff passwords, sign-in and access by role."""
import hashlib
import hmac
import secrets
import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select

from . import config
from .db import get_session
from .models import Staff

COOKIE = "staff"
SESSION_SECONDS = 14 * 24 * 3600
LOCK_SECONDS = 300
LOCK_TRIES = 5          # wrong tries for one login from one place
LOCK_TRIES_PLACE = 30   # wrong tries for any login from one place; staff share the shop's internet
_wrong = {}             # key -> times of recent wrong tries


def _scrypt(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def hash_password(password):
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt)}"


def check_password(password, stored):
    salt, _, digest = stored.partition("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), digest)


_DUMMY = hash_password(secrets.token_hex(8))


def _recent(key):
    times = [t for t in _wrong.get(key, []) if t > time.time() - LOCK_SECONDS]
    if times:
        _wrong[key] = times
    else:
        _wrong.pop(key, None)
    return times


def sign_in(s, login, password, place):
    """Return (staff, None) or (None, error code)."""
    login = login.strip().lower()[:30]
    keys = ((place, login), LOCK_TRIES), (place, LOCK_TRIES_PLACE)
    if any(len(_recent(key)) >= limit for key, limit in keys):
        return None, "err_locked"
    person = s.scalar(select(Staff).where(Staff.login == login, Staff.active))
    # Always do the slow check, so timing does not show which logins exist.
    good = check_password(password, person.password_hash if person else _DUMMY)
    if not (person and good):
        for key, _ in keys:
            _wrong.setdefault(key, []).append(time.time())
        return None, "err_signin"
    _wrong.pop((place, login), None)
    return person, None


def _sign(person, expires):
    # The password hash is part of the key, so a new password signs out every old session.
    key = (config.secret_key() + person.password_hash).encode()
    return hmac.new(key, f"{person.id}.{expires}".encode(), hashlib.sha256).hexdigest()


def set_cookie(response, person, secure):
    expires = int(time.time()) + SESSION_SECONDS
    response.set_cookie(COOKIE, f"{person.id}.{expires}.{_sign(person, expires)}", max_age=SESSION_SECONDS,
                        httponly=True, samesite="lax", secure=secure)


def current_staff(request: Request, s=Depends(get_session)):
    parts = request.cookies.get(COOKIE, "").split(".")
    if len(parts) == 3 and all(p.isascii() for p in parts) and parts[0].isdigit() and parts[1].isdigit():
        person_id, expires, signature = parts
        if len(person_id) < 10 and int(expires) > time.time():
            person = s.get(Staff, int(person_id))
            if person and person.active and hmac.compare_digest(signature, _sign(person, expires)):
                return person
    raise HTTPException(401)


def allow(*roles):
    """Access for these roles. The owner can always enter."""
    def check(person=Depends(current_staff)):
        if person.role != "owner" and person.role not in roles:
            raise HTTPException(403)
        return person
    return check
