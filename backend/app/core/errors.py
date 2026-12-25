from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class NotAllowed(Exception):
    """Raised when the caller may not see / write the resource."""


class ToolRejected(Exception):
    """Raised when a backend-side check rejects a proposed tool call."""


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotAllowed)
    async def _not_allowed(_: Request, exc: NotAllowed) -> JSONResponse:
        return JSONResponse(status_code=403, content={"error": str(exc) or "not allowed"})

    @app.exception_handler(ToolRejected)
    async def _tool_rejected(_: Request, exc: ToolRejected) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": str(exc) or "tool rejected"})
