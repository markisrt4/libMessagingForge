"""! @brief Minimal immutable messaging contracts, independent of any provider."""

from dataclasses import dataclass
from enum import Enum


class MessageDirection(str, Enum):
    """! @brief Distinguish incoming and outgoing messages."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"


class DeliveryState(str, Enum):
    """! @brief Track provider submission separately from delivery."""

    RECEIVED = "received"
    QUEUED = "queued"
    ACCEPTED = "accepted"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Message:
    """! @brief Represent an immutable message within an account."""

    id: str
    account_id: str
    peer: str
    body: str
    direction: MessageDirection
    state: DeliveryState
    timestamp_ms: int

    def __post_init__(self) -> None:
        """! @brief Reject missing identifiers and negative timestamps.
        @param self Current instance.
        """
        if not self.id or not self.account_id or not self.peer:
            raise ValueError("message id, account_id, and peer are required")
        if self.timestamp_ms < 0:
            raise ValueError("timestamp_ms must be nonnegative")
