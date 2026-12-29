import logging
import re
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import auth, config
from .db import get_session
from .routes import counter, kitchen, owner, rider
from .rules import setup
from .web import go, page, save


class PrivateLog(logging.Filter):
    """Keep phone numbers (in searches) and private links out of the server's log."""

    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, path, *rest = record.args
            path = re.sub(r"^/r/[^/?]+", "/r/...", str(path).split("?")[0])
            record.args = (client, method, path, *rest)
        return True


logging.getLogger("uvicorn.access").addFilter(PrivateLog())


@asynccontextmanager
async def lifespan(app):
    config.secret_key()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=config.ROOT / "app" / "static"), name="static")
for module in (counter, kitchen, owner, rider):
    app.include_router(module.router)


@app.middleware("http")
async def headers(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Robots-Tag"] = "noindex"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    if exc.status_code == 401:
        return go("/login")
    return page(request, "missing.html", status=exc.status_code, code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def bad_request(request, exc):
    return page(request, "missing.html", status=400, code=400)


@app.get("/")
def home(request: Request, me=Depends(auth.current_staff)):
    if me.role in ("counter", "kitchen", "rider"):
        return go(f"/{me.role}")
    return go("/owner")


@app.get("/help")
def help_page(request: Request, me=Depends(auth.current_staff)):
    return page(request, "help.html", me)


@app.get("/login")
def login_form(request: Request):
    return page(request, "login.html")


@app.post("/login")
def login(request: Request, login: str = Form(""), password: str = Form(""), s=Depends(get_session)):
    place = request.client.host if request.client else ""
    person, error = auth.sign_in(s, login, password, place)
    if error:
        return page(request, "login.html", status=429 if error == "err_locked" else 403, error=error, login=login)
    response = go("/")
    auth.set_cookie(response, person, request.url.scheme == "https")
    return response


@app.post("/logout")
def logout():
    response = go("/login")
    response.delete_cookie(auth.COOKIE)
    return response


@app.get("/password")
def password_form(request: Request, me=Depends(auth.current_staff)):
    return page(request, "password.html", me)


@app.post("/password")
def password_save(request: Request, old: str = Form(""), new: str = Form(""),
                  me=Depends(auth.current_staff), s=Depends(get_session)):
    response = save(s, lambda: setup.change_own_password(s, me, old, new), "/password",
                    lambda code: page(request, "password.html", me, 400, code))
    if response.status_code == 303:
        auth.set_cookie(response, me, request.url.scheme == "https")
    return response
