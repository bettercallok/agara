from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.agent.loop import handle_chat
from app.core.auth import CurrentUser, require_current_user

router = APIRouter(prefix="/agent", tags=["agent"])


class ChatRequest(BaseModel):
    text: str
    language: str = "en"


class ChatCard(BaseModel):
    action_id: str
    confirm_text: str


class ChatResponse(BaseModel):
    reply: str
    card: ChatCard | None = None


@router.post("/chat", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    user: Annotated[CurrentUser, Depends(require_current_user)],
) -> ChatResponse:
    r = handle_chat(user.id, body.text)
    card = ChatCard(**r.card) if r.card else None
    return ChatResponse(reply=r.text, card=card)
