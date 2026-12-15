"""! @brief Format bridge records for display without Tk."""

from datetime import datetime
from typing import Any


def format_timestamp(milliseconds: str | int | float | None) -> str:
    """! @brief Render Android epoch milliseconds without failing on malformed data.
    @param milliseconds Unix time in milliseconds.
    @return Local timestamp or an empty string.
    """
    if milliseconds is None:
        return ""
    try:
        return datetime.fromtimestamp(int(milliseconds) / 1000).strftime("%b %d, %H:%M")
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


def conversation_label(item: dict[str, Any]) -> str:
    """! @brief Conversation label without leaking data to logs.
    @param item Bridge conversation record.
    @return Display text for the thread.
    """
    return str(item.get("address") or "Unknown contact")
