from datetime import datetime, timedelta

from pydantic import BaseModel, Field


class FreeSlot(BaseModel):
    """A single free window in the user's calendar (local-tz aware)."""

    start: datetime
    end: datetime

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment < self.end


class FreeBusy(BaseModel):
    """Result of a freebusy query over a [from, to] window."""

    from_: datetime = Field(alias="from")
    to: datetime
    slots: list[FreeSlot] = []

    model_config = {"populate_by_name": True}

    def next_slot_after(self, moment: datetime) -> FreeSlot | None:
        for s in self.slots:
            if s.start >= moment or s.contains(moment):
                return s
        return None

    def has_free_at(self, moment: datetime) -> bool:
        return any(s.contains(moment) for s in self.slots)


def minutes(td: timedelta) -> int:
    return int(td.total_seconds() // 60)
