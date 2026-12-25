"""Puts something into a person's chat that they did not ask for, such as an answer."""

from uuid import UUID, uuid5

from app.features.thoughts.models import Thought
from app.voice.context import VoiceContext

from .models import Card, ChatMessage, ThoughtCard


async def tell(ctx: VoiceContext, user_id: UUID, card: Card, about: UUID, event: str) -> None:
    """`about` and `event` together happen once, so saying it twice adds nothing."""
    message_id = uuid5(about, f"{event}:{user_id}")
    await ctx.chat.add(ChatMessage(id=message_id, owner_id=user_id, author="agent", card=card))


async def tell_reply(ctx: VoiceContext, reply: Thought) -> None:
    """A guest answered, and the words of the answer are written."""
    card = ThoughtCard(thought_id=reply.id, owner_id=reply.owner_id)
    await tell(ctx, reply.owner_id, card, reply.id, "replied")
