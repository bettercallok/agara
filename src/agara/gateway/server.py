"""The A2A 1.0 endpoint for every agent we host: /a2a/{agent_id}."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

from a2a.helpers import new_data_part
from a2a.server.context import ServerCallContext
from a2a.server.request_handlers.request_handler import RequestHandler
from a2a.server.request_handlers.response_helpers import agent_card_to_dict
from a2a.server.routes.common import ServerCallContextBuilder
from a2a.server.routes.jsonrpc_dispatcher import JsonRpcDispatcher
from a2a.types.a2a_pb2 import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    HTTPAuthSecurityScheme,
    Message,
    Role,
    SecurityRequirement,
    SecurityScheme,
    StringList,
    Task,
    TaskState,
    TaskStatus,
)
from a2a.utils.errors import (
    PushNotificationNotSupportedError,
    TaskNotCancelableError,
    UnsupportedOperationError,
)
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from agara.agent import asks, inbound
from agara.agent.messages import TASK_TYPE
from agara.config import get_settings
from agara.db import get_session, sessionmaker
from agara.models import Agent, InboundAsk, Invite, User, now
from agara.security import check_callback_token, read_jwt, token_hash

router = APIRouter(prefix="/a2a", tags=["a2a"])


def card_for(agent: Agent, user: User) -> AgentCard:
    """Public facts only: never a calendar, phone number or note."""
    return AgentCard(
        name=f"{user.name}'s agent",
        description=f"Arranges calls for {user.name}.",
        version="1.0.0",
        supported_interfaces=[
            AgentInterface(
                url=f"{get_settings().a2a_base_url}/a2a/{agent.id}",
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        capabilities=AgentCapabilities(streaming=False, push_notifications=True),
        security_schemes={
            "atlas": SecurityScheme(
                http_auth_security_scheme=HTTPAuthSecurityScheme(scheme="bearer", bearer_format="JWT")
            )
        },
        security_requirements=[SecurityRequirement(schemes={"atlas": StringList()})],
        default_input_modes=["application/json", "text/plain", "audio/webm", "audio/mp4", "audio/ogg"],
        default_output_modes=["application/json"],
        skills=[
            AgentSkill(
                id=TASK_TYPE,
                name="Arrange a call",
                description="Finds a time for a call that suits both people.",
                tags=["calls", "scheduling"],
            )
        ],
    )


def _caller(request: Request, agent_id: str) -> uuid.UUID | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    subject = read_jwt("a2a", token, agent_id) if scheme.lower() == "bearer" else None
    return uuid.UUID(subject) if subject else None


class _ContextBuilder(ServerCallContextBuilder):
    def build(self, request: Request) -> ServerCallContext:
        agent_id = str(request.path_params["agent_id"])
        caller = _caller(request, agent_id)
        if caller is None:
            raise StarletteHTTPException(401, "A valid agent token is required")
        return ServerCallContext(
            state={
                "headers": dict(request.headers),
                "agent": uuid.UUID(agent_id),
                "caller": caller,
            }
        )


def to_task(row: InboundAsk) -> Task:
    status = TaskStatus(state=TaskState.Value(f"TASK_STATE_{row.state.upper()}"))
    status.timestamp.FromDatetime(row.updated_at)
    if row.payload:
        status.message.CopyFrom(
            Message(
                message_id=uuid.uuid4().hex,
                role=Role.ROLE_AGENT,
                task_id=str(row.id),
                context_id=row.context_id,
                parts=[new_data_part(row.payload)],
            )
        )
    return Task(id=str(row.id), context_id=row.context_id, status=status)


class Handler(RequestHandler):
    """Tasks live in our own table, because a person may answer hours after the message came in."""

    async def on_message_send(self, params, context) -> Task:
        config = params.configuration.task_push_notification_config
        push = (config.url, config.token) if config.url else None
        async with sessionmaker()() as db:
            row = await inbound.receive(
                db, context.state["agent"], context.state["caller"], params.message, push
            )
            return to_task(row)

    async def on_get_task(self, params, context) -> Task:
        async with sessionmaker()() as db:
            return to_task(
                await inbound.task_for(db, params.id, context.state["agent"], context.state["caller"])
            )

    async def on_cancel_task(self, params, context) -> Task:
        async with sessionmaker()() as db:
            row = await inbound.task_for(db, params.id, context.state["agent"], context.state["caller"])
            if row.state not in inbound.OPEN:
                raise TaskNotCancelableError
            row.state, row.payload = "canceled", None
            await db.commit()
            return to_task(row)

    async def on_message_send_stream(self, params, context) -> AsyncGenerator[Any]:
        raise UnsupportedOperationError
        yield

    async def on_subscribe_to_task(self, params, context) -> AsyncGenerator[Any]:
        raise UnsupportedOperationError
        yield

    async def on_list_tasks(self, params, context):
        raise UnsupportedOperationError

    async def on_get_extended_agent_card(self, params, context):
        raise UnsupportedOperationError

    # The push address comes with the first message and does not change.
    async def on_create_task_push_notification_config(self, params, context):
        raise PushNotificationNotSupportedError

    async def on_get_task_push_notification_config(self, params, context):
        raise PushNotificationNotSupportedError

    async def on_list_task_push_notification_configs(self, params, context):
        raise PushNotificationNotSupportedError

    async def on_delete_task_push_notification_config(self, params, context):
        raise PushNotificationNotSupportedError


_dispatcher = JsonRpcDispatcher(Handler(), _ContextBuilder())
MAX_BODY = 4 * 1024 * 1024  # a 2 MB voice note in base64, with room to spare


@router.post("/callbacks/{ask_id}", status_code=204)
async def callback(
    ask_id: uuid.UUID, x_a2a_notification_token: str = Header(), db: AsyncSession = Depends(get_session)
) -> None:
    """Another agent says a task changed. The body is not trusted; we fetch the task ourselves."""
    if not check_callback_token(ask_id, x_a2a_notification_token):
        raise HTTPException(404)
    await asks.sync(db, ask_id)


@router.post("/{agent_id}")
async def rpc(agent_id: uuid.UUID, request: Request):
    if int(request.headers.get("content-length") or MAX_BODY + 1) > MAX_BODY:
        raise HTTPException(413)
    return await _dispatcher.handle_requests(request)


@router.get("/{agent_id}/.well-known/agent-card.json")
async def agent_card(
    agent_id: uuid.UUID,
    request: Request,
    invite: str | None = None,
    db: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Personal agents are private: the card needs an approved agent's token or a live invite."""
    agent = await db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(404)
    caller = _caller(request, str(agent_id))
    allowed = caller is not None and await inbound.permission(db, agent_id, caller) is not None
    if not allowed and invite:
        row = await db.get(Invite, token_hash(invite))
        allowed = bool(
            row and row.inviter_id == agent.user_id and row.used_at is None and row.expires_at > now()
        )
    if not allowed:
        raise HTTPException(404)
    return agent_card_to_dict(card_for(agent, await db.get_one(User, agent.user_id)))
