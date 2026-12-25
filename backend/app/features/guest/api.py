from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, UploadFile
from fastapi.responses import HTMLResponse

from app.features.thoughts import service as thoughts
from app.features.thoughts.api import read_upload
from app.features.thoughts.models import Kind
from app.voice.context import Context, Owner
from app.voice.errors import KindError, NotFound

from . import page, service, wording
from .models import GuestMoment, GuestThought, LinkIn, ReplyOut, ShareOut, TimeIn


async def slow_down_guessing(request: Request, ctx: Context) -> AsyncIterator[None]:
    caller = request.client.host if request.client else "unknown"
    ctx.wrong_guesses.check(caller)
    try:
        yield
    except NotFound:
        ctx.wrong_guesses.add(caller)
        raise


owner_router = APIRouter(prefix="/v1/thoughts", tags=["guest"])
guest_router = APIRouter(
    prefix="/v1/guest", tags=["guest"], dependencies=[Depends(slow_down_guessing)]
)
page_router = APIRouter()

# A link is a key, so it must not be cached, indexed or passed on to other sites.
PRIVATE_PAGE = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


@owner_router.post("/{thought_id}/link", status_code=201)
async def share_thought(ctx: Context, owner: Owner, thought_id: UUID) -> ShareOut:
    """Make a link to send on WhatsApp. It is shown once, because only its hash is kept."""
    return await service.share(ctx, owner, thought_id)


@owner_router.delete("/{thought_id}/link", status_code=204)
async def stop_sharing(ctx: Context, owner: Owner, thought_id: UUID) -> None:
    """Every link to this thought stops working at once."""
    await service.stop_sharing(ctx, owner, thought_id)


@owner_router.patch("/{thought_id}/link", status_code=204)
async def share_phone(ctx: Context, owner: Owner, thought_id: UUID, body: LinkIn) -> None:
    """Choose whether the guest sees your number and a Call button. Links start without it."""
    await service.share_phone(ctx, owner, thought_id, body.share_phone)


@guest_router.get("/{token}")
async def open_thought(ctx: Context, token: str) -> GuestThought:
    return await service.open_thought(ctx, token)


@guest_router.post("/{token}/time")
async def answer_time(ctx: Context, token: str, body: TimeIn) -> GuestMoment:
    """Choose a time to talk, or say that none suits. The first answer counts."""
    return await service.answer_time(ctx, token, body.start)


@guest_router.post("/{token}/reply", status_code=201)
async def reply(
    ctx: Context,
    jobs: BackgroundTasks,
    token: str,
    kind: Annotated[Kind, Form()],
    client_id: Annotated[UUID, Form()],
    words: Annotated[str | None, Form()] = None,
    duration_ms: Annotated[int | None, Form()] = None,
    file: UploadFile | None = None,
) -> ReplyOut:
    new = service.NewReply(kind, client_id, words, await read_upload(file, kind), duration_ms)
    thought, is_new = await service.reply(ctx, token, new)
    if is_new:
        jobs.add_task(thoughts.write_words, ctx, thought.owner_id, thought.id)
    return ReplyOut()


@page_router.get("/g/{token}", include_in_schema=False)
async def guest_page(ctx: Context, token: str) -> HTMLResponse:
    """WhatsApp fetches this for its preview, so it never marks the thought as opened."""
    try:
        opened = await service.find(ctx, token)
        status = 200
        thought = opened.thought
        shown = wording.preview(
            opened.sender.name, opened.person.nickname, thought.listener_language, thought.kind
        )
    except KindError as error:
        # The page itself still opens, and explains kindly what happened.
        status, shown = error.status, wording.CLOSED
    html = page.render(ctx.settings.guest_page, shown, ctx.settings.public_url)
    return HTMLResponse(html, status, PRIVATE_PAGE)
