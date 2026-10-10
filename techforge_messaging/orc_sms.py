"""Read-only SMS client for the ORC Service Manager proxy.

No Android credential is used here. The client authenticates with the separate
ORC SMS client token. Never log or print response bodies by default.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class SmsClientError(RuntimeError):
    """Sanitized SMS client error (no response bodies or credentials)."""


def token_from_service_manager_env(path: Path | None = None) -> str:
    """Read the local ORC client token without executing shell configuration."""
    path = path or Path.home() / ".config/openroadcode/service-manager/env"
    try:
        if path.stat().st_mode & 0o077:
            raise SmsClientError("SMS configuration permissions are too broad")
        lines = path.read_text().splitlines()
    except OSError as exc:
        raise SmsClientError("Cannot read private SMS configuration") from exc
    values = []
    for line in lines:
        match = re.fullmatch(
            r"""\s*(?:export\s+)?OPENROADCODE_SMS_TOKEN\s*=\s*['"]?([A-Za-z0-9_\-]+)['"]?\s*""",
            line,
        )
        if match:
            values.append(match.group(1))
    if len(values) != 1 or not values[0]:
        raise SmsClientError("Exactly one SMS client token must be configured")
    return values[0]


class OrcSmsClient:
    """Read-only authenticated client for the local Service Manager SMS API."""

    def __init__(self, token: str, base_url: str = "http://127.0.0.1:8769"):
        if not token or any(ch.isspace() for ch in token):
            raise ValueError("Invalid SMS client token")
        if base_url != "http://127.0.0.1:8769":
            raise ValueError("Only the local ORC Service Manager is supported")
        self._token = token
        self._base_url = base_url

    def _get(self, path: str, **params: int) -> list[dict]:
        query = urlencode(params)
        request = Request(
            self._base_url + path + ("?" + query if query else ""),
            headers={"Authorization": "Bearer " + self._token},
        )
        try:
            with urlopen(request, timeout=8) as response:
                if response.status != 200:
                    raise SmsClientError("SMS proxy returned unexpected status")
                raw = response.read(1024 * 1024 + 1)
        except HTTPError as exc:
            raise SmsClientError(f"SMS proxy HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise SmsClientError("SMS proxy unavailable") from exc
        if len(raw) > 1024 * 1024:
            raise SmsClientError("SMS response too large")
        try:
            data = json.loads(raw)
            key = "conversations" if path.endswith("/conversations") else "messages"
            items = data[key]
            if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
                raise ValueError("Unexpected SMS response")
            return items
        except (ValueError, TypeError, KeyError) as exc:
            raise SmsClientError("Invalid SMS proxy response") from exc

    def conversations(self, limit: int = 50) -> list[dict]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be 1..200")
        return self._get("/sms/conversations", limit=limit)

    def messages(self, thread_id: int, limit: int = 50) -> list[dict]:
        if thread_id <= 0 or not 1 <= limit <= 200:
            raise ValueError("thread_id must be positive and limit must be 1..200")
        return self._get("/sms/messages", thread_id=thread_id, limit=limit)
