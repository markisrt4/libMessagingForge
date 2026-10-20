"""Recipient choices and search, independent of Tk and network access."""
from dataclasses import dataclass
import re


def number_digits(value: str) -> str:
    return re.sub(r"[^0-9]", "", value)


def valid_recipient(value: str) -> bool:
    return bool(re.fullmatch(r"\+?[0-9 ().-]{3,32}", value.strip())) and 3 <= len(number_digits(value)) <= 15


@dataclass(frozen=True, repr=False)
class Recipient:
    # Avoid including personal information in incidental diagnostic reprs.
    name: str
    number: str


def recipient_choices(contacts: list[dict], addresses: list[str]) -> tuple[Recipient, ...]:
    """Keep each name/number pair; never use a display name as a unique key."""
    choices = set()
    for item in contacts:
        number = str(item.get("number") or "").strip()
        name = str(item.get("name") or "").strip()
        if valid_recipient(number):
            choices.add((name, number))
    known = {number_digits(number) for _, number in choices}
    for address in addresses:
        number = address.strip()
        if valid_recipient(number) and number_digits(number) not in known:
            choices.add(("", number))
            known.add(number_digits(number))
    return tuple(Recipient(name, number) for name, number in sorted(
        choices, key=lambda pair: (pair[0].casefold(), pair[1])))


def search_recipients(choices: tuple[Recipient, ...], query: str) -> tuple[Recipient, ...]:
    query = query.strip().casefold()
    digits = number_digits(query)
    # Only ignore number punctuation for a number query, not names with digits.
    numeric = bool(digits) and all(ch in "+0123456789 ().-" for ch in query)
    return tuple(choice for choice in choices if not query
                 or query in choice.name.casefold() or query in choice.number.casefold()
                 or (numeric and digits in number_digits(choice.number)))
