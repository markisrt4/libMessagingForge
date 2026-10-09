"""Contracts for independently implemented message transports."""
from typing import Protocol
from .models import Message


class MessagingTransport(Protocol):
    def send(self, *, account_id: str, peer: str, body: str, idempotency_key: str) -> str:
        """Submit a user-authorized message and return the provider request ID.

        A returned ID does not imply carrier delivery.
        """
        ...

    def receive(self, *, after_cursor: str | None = None) -> tuple[list[Message], str | None]:
        """Return inbound events and an opaque continuation cursor."""
        ...
