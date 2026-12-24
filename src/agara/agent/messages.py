"""What agents send each other: fixed fields inside an A2A data part. Everything is validated here."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from agara.matching import Window

TASK_TYPE = "arrange_call"
Method = Literal["phone", "whatsapp", "meet"]
Minutes = Annotated[int, Field(ge=5, le=120)]


class WindowIn(BaseModel):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def _ordered(self) -> "WindowIn":
        if self.end <= self.start:
            raise ValueError("a window must end after it starts")
        return self

    def window(self) -> Window:
        return Window(self.start, self.end)


class _Payload(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CallAsk(_Payload):
    type: Literal["call_ask"] = "call_ask"
    minutes: Minutes
    windows: list[WindowIn] = Field(min_length=1, max_length=60)
    expires: AwareDatetime


class CallCounter(_Payload):
    """Other times. by_person: a person offered them. Otherwise the agent found them nearby."""

    type: Literal["call_counter"] = "call_counter"
    starts: list[AwareDatetime] = Field(max_length=5)  # empty when they only sent words
    by_person: bool
    words: str = Field(default="", max_length=1000)


class CallAccept(_Payload):
    type: Literal["call_accept"] = "call_accept"
    start: AwareDatetime


class CallConfirm(_Payload):
    type: Literal["call_confirm"] = "call_confirm"
    start: AwareDatetime
    method: Method
    # Only a real Meet link gets through, so another agent cannot plant any other link.
    join_url: str | None = Field(default=None, pattern=r"^https://meet\.google\.com/[a-z0-9-]+$")


ToRecipient = TypeAdapter(Annotated[CallAsk | CallConfirm, Field(discriminator="type")])
ToAsker = TypeAdapter(Annotated[CallCounter | CallAccept, Field(discriminator="type")])


def iso(starts: list[datetime]) -> list[str]:
    return [s.isoformat() for s in starts]


def times(raw: list[str]) -> list[datetime]:
    return [datetime.fromisoformat(s) for s in raw]
