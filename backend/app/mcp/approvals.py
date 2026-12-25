"""One tap on a confirm card allows one call, with exactly the details on that card."""

from typing import Any, Protocol
from uuid import UUID, uuid4


class Approvals(Protocol):
    """The actions feature implements this over its own table."""

    async def use(
        self, owner_id: UUID, approval_id: UUID, tool: str, details: dict[str, Any]
    ) -> bool:
        """Spend an approval. True once, and only for the same owner, tool and details."""


class MemoryApprovals:
    """For tests, and until the actions feature has its own."""

    def __init__(self):
        self._waiting: dict[UUID, tuple[UUID, str, dict[str, Any]]] = {}

    def approve(self, owner_id: UUID, tool: str, details: dict[str, Any]) -> UUID:
        """Called when the person taps confirm. Never by a model."""
        approval_id = uuid4()
        self._waiting[approval_id] = (owner_id, tool, details)
        return approval_id

    async def use(self, owner_id, approval_id, tool, details):
        if self._waiting.get(approval_id) != (owner_id, tool, details):
            return False
        del self._waiting[approval_id]
        return True
