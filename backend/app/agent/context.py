"""
Prompt-context builder (SRS §6, "Building a prompt").

Code decides what the model may see; the model never reaches data itself.
For Day 1 we assemble the context dict and hand it to the (mocked) agent loop.
Akshat / Vaishnavi will wire real memory + person data in on their passes.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class AgentContext:
    user_id: str
    user_name: str
    language: str
    now: datetime
    person_name: str | None = None
    person_phone: str | None = None
    memories: list[str] | None = None  # at most 5

    def to_dict(self) -> dict[str, Any]:
        return {
            "user": {"id": self.user_id, "name": self.user_name, "language": self.language},
            "now": self.now.isoformat(),
            "person": None if not self.person_name else {
                "name": self.person_name, "phone": self.person_phone,
            },
            "memories": self.memories or [],
        }
