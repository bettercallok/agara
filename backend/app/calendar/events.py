"""One thing in someone's calendar, as their own agent shows it to them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CalendarEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Empty for an event with no name, or one Google only calls "busy".
    title: str
    start: datetime
    end: datetime
    all_day: bool = False
