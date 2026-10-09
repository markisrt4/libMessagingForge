"""Minimal immutable messaging contracts, independent of any provider."""
from dataclasses import dataclass
from enum import Enum


class MessageDirection(str, Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class DeliveryState(str, Enum):
    RECEIVED = "received"
    QUEUED = "queued"
    ACCEPTED = "accepted"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Message:
    id: str
    account_id: str
    peer: str
    body: str
    direction: MessageDirection
    state: DeliveryState
    timestamp_ms: int

    def __post_init__(self) -> None:
        if not self.id or not self.account_id or not self.peer:
            raise ValueError("message id, account_id, and peer are required")
        if self.timestamp_ms < 0:
            raise ValueError("timestamp_ms must be nonnegative")
