"""A few thoughts between Om and the people he loves, so no screen starts empty.

With a Sarvam key they go through the real pipeline and get a real read-aloud voice. Without
one, the translations written here are used.
"""

from dataclasses import dataclass
from uuid import UUID, uuid5

from app.features.thoughts import service as thoughts
from app.features.thoughts.service import NewThought

from .context import VoiceContext

_NAMESPACE = UUID("6f0c2a52-4b8e-4f5e-9d57-0c1b7b1f2a10")


@dataclass(frozen=True)
class Line:
    words: str
    language: str
    translation: str | None = None


@dataclass(frozen=True)
class Exchange:
    nickname: str
    sent: Line
    reply: Line


EXCHANGES = [
    Exchange(
        "Dadi",
        Line(
            "I made your dal today. It was nearly as good as yours.",
            "en-IN",
            "आज मैंने आपकी वाली दाल बनाई। लगभग आपके जैसी ही बनी थी।",
        ),
        Line(
            "अगली बार हींग थोड़ी पहले डालना। रविवार को फ़ोन करना।",
            "hi-IN",
            "Next time, add the hing a little earlier. Call me on Sunday.",
        ),
    ),
    Exchange(
        "Riya",
        Line("Saw a pottery wheel today and thought of you.", "en-IN"),
        Line("Let's finally go! I'm free on Saturday.", "en-IN"),
    ),
]


async def add_demo_data(ctx: VoiceContext, owner_id: UUID) -> None:
    """Safe to run again: the same lines are never added twice."""
    people = {person.nickname: person.id for person in await ctx.directory.people(owner_id)}
    for exchange in EXCHANGES:
        person_id = people.get(exchange.nickname)
        if person_id is None:
            continue
        sent_id = await _add(ctx, owner_id, person_id, exchange.sent)
        await thoughts.mark_sent(ctx, await thoughts.get(ctx, owner_id, sent_id))
        await _add(ctx, owner_id, person_id, exchange.reply, reply_to=sent_id)


async def _add(
    ctx: VoiceContext, owner_id: UUID, person_id: UUID, line: Line, reply_to: UUID | None = None
) -> UUID:
    new = NewThought(
        person_id=person_id,
        kind="text",
        client_id=uuid5(_NAMESPACE, line.words),
        words=line.words,
        from_side="them" if reply_to else "me",
        reply_to=reply_to,
    )
    thought, is_new = await thoughts.create(ctx, owner_id, new)
    if is_new and ctx.speech:
        await thoughts.write_words(ctx, owner_id, thought.id)
    elif is_new:
        written = {
            "words_language": line.language,
            "translation": line.translation,
            "words_state": "ready",
        }
        await ctx.thoughts.update(owner_id, thought.id, written)
    return thought.id
