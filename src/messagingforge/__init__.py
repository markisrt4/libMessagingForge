"""! @brief Public messaging contracts. Importing the core requires no desktop or bridge."""

from .models import DeliveryState, Message, MessageDirection
from .transports import MessagingTransport

__all__ = ["DeliveryState", "Message", "MessageDirection", "MessagingTransport"]
