"""! @brief Contracts for independently implemented message transports."""

from typing import Protocol

from .models import Message


class MessagingTransport(Protocol):
    """! @brief Define the provider boundary for authorized sends and inbound events."""

    def send(self, *, account_id: str, peer: str, body: str, idempotency_key: str) -> str:
        """! @brief Submit a user-authorized message and return the provider request ID.

        A returned ID does not imply carrier delivery.
        @param self Current instance.
        @param account_id Sending identity.
        @param peer Destination address.
        @param body Message text.
        @param idempotency_key Stable key for a single logical send.
        @return Provider submission result, without a delivery guarantee.
        """
        ...

    def receive(self, *, after_cursor: str | None = None) -> tuple[list[Message], str | None]:
        """! @brief Return inbound events and an opaque continuation cursor.
        @param self Current instance.
        @param after_cursor Last consumed position or None to begin.
        @return Inbound events and the next cursor.
        """
        ...
