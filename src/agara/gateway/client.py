"""Our agents speaking A2A to other agents."""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import httpx
from a2a.client import (
    A2ACardResolver,
    A2AClientError,
    AgentCardResolutionError,
    Client,
    ClientCallContext,
    ClientConfig,
    ClientFactory,
)
from a2a.helpers import get_data_parts, new_data_part, new_raw_part, new_text_part
from a2a.types.a2a_pb2 import (
    CancelTaskRequest,
    GetTaskRequest,
    Message,
    Role,
    SendMessageRequest,
    Task,
    TaskPushNotificationConfig,
    TaskState,
)
from a2a.utils.errors import A2AError, InternalError
from pydantic import BaseModel

from agara.config import get_settings
from agara.security import callback_token, issue_jwt

# Tests replace this to reach the app in-process.
http_client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient


class Refused(Exception):
    """The other agent answered and said no. Trying again will not help."""


class Unreachable(Exception):
    """No clear answer. The message may or may not have arrived."""


@contextmanager
def _sorted_errors() -> Iterator[None]:
    try:
        yield
    except AgentCardResolutionError as e:  # a private agent hides its card from strangers
        raise (Refused if e.status_code == 404 else Unreachable)(type(e).__name__) from e
    except (A2AClientError, InternalError, httpx.HTTPError) as e:
        raise Unreachable(type(e).__name__) from e
    except A2AError as e:
        raise Refused(type(e).__name__) from e


@dataclass
class Voice:
    data: bytes
    mime: str


@dataclass
class Peer:
    """One of our agents, talking to one other agent."""

    me: uuid.UUID
    other: uuid.UUID

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {issue_jwt('a2a', str(self.me), str(self.other))}"}

    def _http(self) -> httpx.AsyncClient:
        return http_client_factory(headers=self._headers(), timeout=60)

    async def _connect(self, http: httpx.AsyncClient) -> Client:
        base = f"{get_settings().a2a_base_url}/a2a/{self.other}"
        card = await A2ACardResolver(http, base).get_agent_card()
        return ClientFactory(ClientConfig(httpx_client=http, streaming=False)).create(card)

    async def send(
        self,
        payload: BaseModel,
        *,
        message_id: str,
        ask_id: uuid.UUID,
        task_id: str | None = None,
        text: str = "",
        voice: Voice | None = None,
    ) -> Task:
        parts = [new_data_part(payload.model_dump(mode="json"))]
        if text:
            parts.append(new_text_part(text))
        if voice:
            parts.append(new_raw_part(voice.data, media_type=voice.mime))
        message = Message(
            message_id=message_id,
            role=Role.ROLE_USER,
            parts=parts,
            context_id=str(ask_id),
            task_id=task_id or "",
        )
        request = SendMessageRequest(message=message)
        request.configuration.task_push_notification_config.CopyFrom(
            TaskPushNotificationConfig(
                url=f"{get_settings().a2a_base_url}/a2a/callbacks/{ask_id}", token=callback_token(ask_id)
            )
        )
        with _sorted_errors():
            return await self._send(request)

    async def _send(self, request: SendMessageRequest) -> Task:
        async with self._http() as http:
            client = await self._connect(http)
            async for event in client.send_message(request, context=ClientCallContext()):
                if event.HasField("task"):
                    return event.task
        raise Unreachable("the agent did not return a task")

    async def get_task(self, task_id: str) -> Task:
        with _sorted_errors():
            async with self._http() as http:
                return await (await self._connect(http)).get_task(GetTaskRequest(id=task_id))

    async def cancel(self, task_id: str) -> Task:
        with _sorted_errors():
            async with self._http() as http:
                return await (await self._connect(http)).cancel_task(CancelTaskRequest(id=task_id))


def payload_of(task: Task) -> dict | None:
    data = get_data_parts(task.status.message.parts)
    return data[0] if data and isinstance(data[0], dict) else None


def state_of(task: Task) -> str:
    return TaskState.Name(task.status.state).removeprefix("TASK_STATE_").lower()
