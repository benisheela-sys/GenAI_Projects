from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status: int, error: str, message: str):
        self.status, self.error, self.message = status, error, message


def slot_taken() -> ApiError:
    return ApiError(409, "SLOT_TAKEN", "This slot was just booked. Please pick another time.")


def install(app: FastAPI):
    """Every error leaves the API as {"error": CODE, "message": text}."""

    @app.exception_handler(ApiError)
    async def api_error(_: Request, e: ApiError):
        return JSONResponse({"error": e.error, "message": e.message}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        first = e.errors()[0]
        field = str(first["loc"][-1]).replace("_", " ")
        message = first["msg"].removeprefix("Value error, ")
        return JSONResponse({"error": "INVALID_INPUT", "message": f"{field}: {message}"}, 422)
