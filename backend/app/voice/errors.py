"""Errors a person can act on. The message is shown to them, so write it for them."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class KindError(Exception):
    status = 400


class Refused(KindError):
    status = 422


class NotFound(KindError):
    status = 404


class Gone(KindError):
    status = 410


class TooMany(KindError):
    status = 429


async def _answer(_: Request, error: KindError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status)


def install_errors(app: FastAPI) -> None:
    app.add_exception_handler(KindError, _answer)
