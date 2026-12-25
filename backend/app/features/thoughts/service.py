"""The rules for thoughts, and the only file that saves them."""

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid5

from app.voice.context import VoiceContext
from app.voice.errors import NotFound, Refused
from app.voice.files import mime_of
from app.voice.languages import normalise
from app.voice.media import clean_photo, voice_extension
from app.voice.pipeline import Voice, carry

from .models import MAX_SECONDS, MAX_WORDS, Kind, SeenThought, Side, Thought, ThoughtOut, now

log = logging.getLogger("agara.thoughts")

# A job lost to a restart can be started again after this long.
STUCK_AFTER = timedelta(minutes=2)


@dataclass(frozen=True)
class NewThought:
    person_id: UUID
    kind: Kind
    client_id: UUID
    words: str | None = None
    file: bytes | None = None
    duration_ms: int | None = None
    from_side: Side = "me"
    reply_to: UUID | None = None


async def create(ctx: VoiceContext, owner_id: UUID, new: NewThought) -> tuple[Thought, bool]:
    """Keep a thought. Returns it, and whether it is new."""
    thought_id = id_for(new.reply_to or owner_id, new.client_id)
    if existing := await ctx.thoughts.get(owner_id, thought_id):
        return existing, False

    person = await ctx.directory.person(owner_id, new.person_id)
    if person is None:
        raise NotFound("That person isn't in your circle.")
    listener = person if new.from_side == "me" else await ctx.directory.profile(owner_id)
    thought = Thought(
        id=thought_id,
        owner_id=owner_id,
        person_id=new.person_id,
        kind=new.kind,
        from_side=new.from_side,
        reply_to=new.reply_to,
        listener_language=normalise(listener.language) or "en-IN",
        sent_at=now() if new.from_side == "them" else None,
        **await _keep_content(ctx, f"{owner_id}/{thought_id}", new),
    )
    is_new = await ctx.thoughts.add(thought)
    return thought, is_new


def id_for(sender_id: UUID, client_id: UUID) -> UUID:
    """The thought's ID, worked out from the one its phone made.

    Phones send again after a bad signal, and this way a resend finds the first copy. The
    sender (a user, or the thought a guest is answering) keeps one phone from reaching
    another's IDs.
    """
    return uuid5(sender_id, str(client_id))


async def _keep_content(ctx: VoiceContext, folder: str, new: NewThought) -> dict[str, Any]:
    """Check what was sent, store its file, and return the fields that describe it."""
    if new.kind == "text":
        words = tidy_words(new.words)
        if not words:
            raise Refused("Write a line first.")
        return {"words": words}

    if new.kind == "voice":
        if not new.file:
            raise Refused("The recording is missing. Please record it again.")
        length = checked_length(new.duration_ms)
        path = f"{folder}/voice{voice_extension(new.file)}"
        await ctx.files.put(path, new.file)
        # A note from the chat comes with its words, as the agent has listened to it already.
        words = tidy_words(new.words)
        return {"voice_path": path, "duration_ms": length, "words": words}

    if not new.file:
        raise Refused("Pick a photo first.")
    caption = tidy_words(new.words)
    path = f"{folder}/photo.jpg"
    await ctx.files.put(path, await clean_photo(new.file))
    # A photo with no caption has no words to look for.
    return {"photo_path": path, "words": caption, "words_state": "pending" if caption else "ready"}


def checked_length(duration_ms: int | None) -> int | None:
    # A little slack, because phones stop a recording slightly late.
    if duration_ms is not None and not 0 < duration_ms <= (MAX_SECONDS + 1) * 1000:
        raise Refused(f"A voice note can be up to {MAX_SECONDS} seconds long.")
    return duration_ms


def tidy_words(words: str | None) -> str | None:
    words = (words or "").strip()
    if len(words) > MAX_WORDS:
        raise Refused(f"Please keep it under {MAX_WORDS} letters.")
    return words or None


async def get(ctx: VoiceContext, owner_id: UUID, thought_id: UUID) -> Thought:
    thought = await ctx.thoughts.get(owner_id, thought_id)
    if thought is None:
        raise NotFound("We can't find that thought.")
    return thought


async def write_words(ctx: VoiceContext, owner_id: UUID, thought_id: UUID) -> None:
    """The background job: find the words and carry them across. Never raises."""
    thought = await ctx.thoughts.get(owner_id, thought_id)
    if thought is None or thought.words_state != "pending":
        return

    async def save(changes: dict[str, Any]) -> None:
        audio = changes.pop("read_aloud", None)
        if audio:
            # Named by revision, so an old player never gets new words with an old voice.
            path = f"{owner_id}/{thought_id}/aloud-{thought.revision}.mp3"
            await ctx.files.put(path, audio)
            changes["read_aloud_path"] = path
        await ctx.thoughts.update(owner_id, thought_id, changes, thought.revision)

    try:
        person = await ctx.directory.person(owner_id, thought.person_id)
        is_mine = thought.from_side == "me"
        speaker = await ctx.directory.profile(owner_id) if is_mine else person
        said: Voice | str
        if thought.words is not None:
            said = thought.words
        else:
            audio = await ctx.files.get(thought.voice_path)
            said = Voice(audio, mime_of(thought.voice_path))
        await carry(
            ctx.speech,
            said,
            thought.listener_language,
            save,
            has_voice=thought.voice_path is not None,
            keyterms=[person.nickname] if person else None,
            speaker_gender=speaker.gender if speaker else None,
        )
    except Exception as error:  # noqa: BLE001
        # Only the kind of error: its message could hold a file name or someone's words.
        log.error("words job failed: %s", type(error).__name__)
        await ctx.thoughts.update(owner_id, thought_id, {"words_state": "failed"}, thought.revision)

    if thought.from_side == "them":
        done = await ctx.thoughts.get(owner_id, thought_id)
        for hook in ctx.on_reply:
            try:
                await hook(done)
            except Exception as error:  # noqa: BLE001
                log.error("reply hook failed: %s", type(error).__name__)


async def correct_words(ctx: VoiceContext, owner_id: UUID, thought_id: UUID, words: str) -> Thought:
    """Fix the written words. The recording is never touched."""
    fixed = tidy_words(words)
    if not fixed:
        raise Refused("Write a line first.")
    thought = await get(ctx, owner_id, thought_id)
    if thought.from_side != "me":
        raise Refused("Only the person who said it can change the words.")
    return await _redo(ctx, thought, words=fixed, words_language=None)


async def try_words_again(ctx: VoiceContext, owner_id: UUID, thought_id: UUID) -> Thought:
    thought = await get(ctx, owner_id, thought_id)
    return await _redo(ctx, thought) if can_retry(thought) else thought


def can_retry(thought: Thought) -> bool:
    is_stuck = thought.words_state == "pending" and now() - thought.updated_at > STUCK_AFTER
    return is_stuck or thought.words_state in ("failed", "partial")


async def _redo(ctx: VoiceContext, thought: Thought, **changes: Any) -> Thought:
    changes |= {
        "translation": None,
        "read_aloud_path": None,
        "words_state": "pending",
        "revision": thought.revision + 1,
    }
    redone = await ctx.thoughts.update(thought.owner_id, thought.id, changes, thought.revision)
    # Someone else redid it a moment ago, so theirs is the newest.
    return redone or await get(ctx, thought.owner_id, thought.id)


async def mark_opened(ctx: VoiceContext, thought: Thought) -> Thought:
    if thought.opened_at:
        return thought
    changes = {"opened_at": now()}
    return await ctx.thoughts.update(thought.owner_id, thought.id, changes) or thought


async def mark_sent(ctx: VoiceContext, thought: Thought) -> Thought:
    if thought.sent_at:
        return thought
    changes = {"sent_at": now()}
    return await ctx.thoughts.update(thought.owner_id, thought.id, changes) or thought


async def show(ctx: VoiceContext, thought: Thought) -> ThoughtOut:
    async def link(path: str | None) -> str | None:
        return await ctx.files.link(path) if path else None

    return ThoughtOut(
        voice_url=await link(thought.voice_path),
        photo_url=await link(thought.photo_path),
        read_aloud_url=await link(thought.read_aloud_path),
        can_retry=can_retry(thought),
        **{
            name: getattr(thought, name)
            for name in ThoughtOut.model_fields
            if not name.endswith("_url") and name != "can_retry"
        },
    )


async def show_receiver(ctx: VoiceContext, thought: Thought) -> SeenThought:
    shown = await show(ctx, thought)
    return SeenThought(**{name: getattr(shown, name) for name in SeenThought.model_fields})
