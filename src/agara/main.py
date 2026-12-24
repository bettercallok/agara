from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from agara.agent.common import AskError
from agara.api import asks, auth, calls, link, me, media, people
from agara.api.deps import DB
from agara.gateway import server as gateway
from agara.logs import setup_logging

WEB = Path(__file__).parent / "web"
CSP = (
    "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)

setup_logging()
app = FastAPI(title="AI Atlas", version="0.1.0", description="Agents find the moment. People just talk.")
for module in (auth, me, people, asks, calls, media, link, gateway):
    app.include_router(module.router)


@app.exception_handler(AskError)
async def ask_error(_: Request, e: AskError) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=e.status)


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"  # links carry tokens
    if not request.url.path.startswith(("/docs", "/redoc")):
        response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/api") and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/healthz", include_in_schema=False)
async def health(db: DB) -> dict[str, str]:
    await db.execute(text("select 1"))
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
@app.get("/i/{code}", include_in_schema=False)
async def home_page() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/r/{token}", include_in_schema=False)
async def link_page() -> FileResponse:
    return FileResponse(WEB / "link.html")


app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
