"""Links that let someone with no app open one thought and answer it."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote
from uuid import UUID

from app.features.thoughts import service as thoughts
from app.features.thoughts.models import Kind, Thought, now
from app.voice.context import Person, Profile, VoiceContext
from app.voice.errors import Gone, NotFound, Refused, TooMany
from app.voice.phone import international

from .models import GuestLink, GuestThought, ShareOut
from .wording import share_message

NOT_FOUND = "This link doesn't work. Ask for a new one."
EXPIRED = "This link has expired. Ask for a new one."


@dataclass(frozen=True)
class Opened:
    """A thought reached through a valid link, and the two people it is between."""

    thought: Thought
    sender: Profile
    person: Person
    link: GuestLink


@dataclass(frozen=True)
class NewReply:
    kind: Kind
    client_id: UUID
    words: str | None = None
    file: bytes | None = None
    duration_ms: int | None = None


async def share(ctx: VoiceContext, owner_id: UUID, thought_id: UUID) -> ShareOut:
    """Make a link to a thought. This is the moment it counts as sent."""
    thought = await thoughts.get(ctx, owner_id, thought_id)
    if thought.from_side != "me":
        raise Refused("You can only share a thought you made.")
    person = await ctx.directory.person(owner_id, thought.person_id)
    if person is None:
        raise NotFound("That person isn't in your circle.")

    token = secrets.token_urlsafe(32)
    expires_at = now() + timedelta(days=ctx.settings.guest_link_days)
    await ctx.guest_links.add(
        GuestLink(
            token_hash=hash_token(token),
            owner_id=owner_id,
            thought_id=thought.id,
            expires_at=expires_at,
        )
    )
    await thoughts.mark_sent(ctx, thought)

    url = f"{ctx.settings.public_url.rstrip('/')}/g/{token}"
    message = share_message(person, url)
    phone = international(person.whatsapp_phone)
    return ShareOut(
        url=url,
        message=message,
        whatsapp_url=whatsapp_link(message, phone),
        opens_chat=phone is not None,
        expires_at=expires_at,
        my_phone=await _phone_of(ctx, owner_id),
    )


async def share_phone(ctx: VoiceContext, owner_id: UUID, thought_id: UUID, is_shared: bool) -> None:
    """Let the guest call the sender back, or stop letting them."""
    await thoughts.get(ctx, owner_id, thought_id)
    if is_shared and not await _phone_of(ctx, owner_id):
        raise Refused("Add your phone number to your profile first.")
    await ctx.guest_links.share_phone(owner_id, thought_id, is_shared)


async def _phone_of(ctx: VoiceContext, owner_id: UUID) -> str | None:
    return international((await ctx.directory.profile(owner_id)).phone)


def whatsapp_link(message: str, phone: str | None = None) -> str:
    """Opens WhatsApp with the message filled in: on this number's chat, or to pick one."""
    return f"https://wa.me/{(phone or '').removeprefix('+')}?text={quote(message)}"


async def stop_sharing(ctx: VoiceContext, owner_id: UUID, thought_id: UUID) -> None:
    await thoughts.get(ctx, owner_id, thought_id)
    await ctx.guest_links.revoke(owner_id, thought_id)


async def find(ctx: VoiceContext, token: str) -> Opened:
    """What a link leads to. Looking does not mark it as opened."""
    link = await ctx.guest_links.find(hash_token(token))
    if link is None:
        raise NotFound(NOT_FOUND)
    if link.revoked_at or link.expires_at <= now():
        raise Gone(EXPIRED)
    # From here on everything is read as the owner, so the usual row rules apply.
    thought = await ctx.thoughts.get(link.owner_id, link.thought_id)
    person = thought and await ctx.directory.person(link.owner_id, thought.person_id)
    if not thought or not person:
        raise Gone(EXPIRED)
    return Opened(thought, await ctx.directory.profile(link.owner_id), person, link)


async def open_thought(ctx: VoiceContext, token: str) -> GuestThought:
    opened = await find(ctx, token)
    thought = await thoughts.mark_opened(ctx, opened.thought)
    shown = await thoughts.show(ctx, thought)
    return GuestThought(
        from_name=opened.sender.name,
        from_photo_url=opened.sender.photo_url,
        from_phone=international(opened.sender.phone) if opened.link.share_phone else None,
        nickname=opened.person.nickname,
        listener_language=thought.listener_language,
        kind=shown.kind,
        voice_url=shown.voice_url,
        duration_ms=shown.duration_ms,
        photo_url=shown.photo_url,
        words=shown.words,
        words_language=shown.words_language,
        translation=shown.translation,
        read_aloud_url=shown.read_aloud_url,
        words_state=shown.words_state,
        sent_at=thought.sent_at or thought.created_at,
        replied=bool(await ctx.thoughts.list(thought.owner_id, reply_to=thought.id)),
    )


async def reply(ctx: VoiceContext, token: str, new: NewReply) -> tuple[Thought, bool]:
    """Keep a guest's answer for the person who sent the thought."""
    if new.kind == "photo":
        raise Refused("Please reply with your voice or a line.")
    thought = (await find(ctx, token)).thought
    earlier = {row.id for row in await ctx.thoughts.list(thought.owner_id, reply_to=thought.id)}
    is_resend = thoughts.id_for(thought.id, new.client_id) in earlier
    if len(earlier) >= ctx.settings.guest_replies_per_link and not is_resend:
        raise TooMany("That's all the replies this link can hold. Ask for a new one.")
    return await thoughts.create(
        ctx,
        thought.owner_id,
        thoughts.NewThought(
            person_id=thought.person_id,
            kind=new.kind,
            client_id=new.client_id,
            words=new.words,
            file=new.file,
            duration_ms=new.duration_ms,
            from_side="them",
            reply_to=thought.id,
        ),
    )


def hash_token(token: str) -> str:
    # The token is 256 random bits, so a plain fast hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()
