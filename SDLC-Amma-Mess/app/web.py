"""Helpers shared by all pages."""
import re

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from sqlalchemy.exc import IntegrityError

from . import config, db
from .i18n import TEXT, translator
from .rules.common import RuleError

templates = Jinja2Templates(directory=config.ROOT / "app" / "templates")
STATUS = {"received": "Received", "cooking": "Cooking", "ready": "Ready", "picked_up": "Picked up",
          "delivered": "Delivered", "cancelled": "Cancelled", "changed": "Changed"}


def day_name(day):
    ahead = (day - db.now().date()).days
    return {0: "Today", 1: "Tomorrow"}.get(ahead) or f"{day.day} {day:%b}"


templates.env.filters["clock"] = lambda t: (
    t.astimezone(db.IST) if getattr(t, "tzinfo", None) else t).strftime("%I:%M %p").lstrip("0")
templates.env.filters["day"] = day_name
templates.env.filters["date_only"] = lambda d: f"{d.day} {d:%b}"
templates.env.filters["date"] = lambda t: f"{t.astimezone(db.IST).day} {t.astimezone(db.IST):%b}"
ENTRY = {"charge": "Order", "return": "Order money returned", "payment": "Paid", "topup": "Top-up",
         "refund": "Refund", "reversal": "Correction"}


def money(amount):
    return f"-₹{-amount}" if amount < 0 else f"₹{amount}"


templates.env.filters["money"] = money
templates.env.globals.update(STATUS=STATUS, ENTRY=ENTRY)


# ---------- Keeping what was typed when a form is refused ----------

async def remember(request: Request):
    """Router dependency: keeps the sent form, so page() can fill it in again."""
    request.state.typed = await request.form() if request.method == "POST" else None


def _refused(context, action):
    return context.get("typed") is not None and context["request"].url.path == action


def _old(context, action, name, default=""):
    """The typed value if the form at this address was refused; otherwise the saved one."""
    value = context["typed"].get(name, "") if _refused(context, action) else default
    return "" if value is None else value


def _ticked(context, action, name, value, default=False):
    return str(value) in context["typed"].getlist(name) if _refused(context, action) else default


templates.env.globals.update(refused=pass_context(_refused), old=pass_context(_old), ticked=pass_context(_ticked))


# ---------- Pages ----------

def page(request, name, person=None, status=None, error=None, **data):
    error = error if error in TEXT else None
    return templates.TemplateResponse(request, name, {
        "t": translator("en"), "lang": "en", "me": person, "error": error,
        "saved": "ok_saved" if not error and "saved" in request.query_params else None,
        "typed": getattr(request.state, "typed", None) if error else None, **data},
        status_code=status or (400 if error else 200))


def go(url):
    return RedirectResponse(url, status_code=303)


def save(s, change, url, show):
    """Run a change and commit it. If a rule refuses, undo it and show the page again with the reason.

    url may be a function that gets the result of the change.
    """
    try:
        result = change()
        s.commit()
    except RuleError as refused:
        s.rollback()
        return show(refused.code)
    except IntegrityError:
        s.rollback()
        return show("err_busy")
    url = url(result) if callable(url) else url
    return go(url + ("&" if "?" in url else "?") + "saved=1")


def quantities(form):
    """{item id: quantity} from fields named q_<item id>."""
    wanted = {}
    for key, value in form.items():
        if match := re.fullmatch(r"q_([0-9]{1,9})", key):
            value = str(value).strip() or "0"
            if not re.fullmatch(r"[0-9]{1,4}", value):
                raise RuleError("err_qty")
            wanted[int(match[1])] = int(value)
    return wanted
