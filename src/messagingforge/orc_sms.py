"""! @brief Authenticated SMS client for the ORC Service Manager proxy.

No Android credential is used here. The client authenticates with the separate
ORC SMS client token. Never log or print response bodies by default.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def urlopen(request: Request, timeout: float) -> Any:
    """! @brief Loopback credentials must never pass through environment proxies or redirects.
    @param request HTTP request for the local bridge.
    @param timeout Maximum wait in seconds.
    @return HTTP response without redirect following.
    """
    return build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=timeout)


def sms_port(value: str) -> int:
    """! @brief Validate a TCP port supplied on the command line.
    @param value Input to validate or normalize.
    @return Validated port.
    """
    try:
        port = int(value)
    except ValueError:
        raise ValueError("SMS port must be 1..65535") from None
    if not 1 <= port <= 65535:
        raise ValueError("SMS port must be 1..65535")
    return port


def add_connection_arguments(parser: argparse.ArgumentParser) -> None:
    """! @brief Register shared bridge connection options.
    @param parser Command line argument parser.
    """
    parser.add_argument(
        "--port", type=sms_port, default=8769, help="Loopback SMS proxy/tunnel port (default: 8769)"
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Private env-format SMS token file (default: local Termux config)",
    )


class SmsClientError(RuntimeError):
    """! @brief Sanitized SMS client error (no response bodies or credentials)."""


def token_from_service_manager_env(path: Path | None = None) -> str:
    """! @brief Read the local ORC client token without executing shell configuration.
    @param path Private service manager environment file.
    @return SMS credential.
    """
    path = path or Path.home() / ".config/openroadcode/service-manager/env"
    try:
        if path.stat().st_mode & 0o077:
            raise SmsClientError("SMS configuration permissions are too broad")
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        raise SmsClientError(
            "Local SMS configuration is missing. Runtime pairing does not grant "
            "SMS access. This client requires a local Termux SMS proxy or an "
            "SSH tunnel to it; the Linux Service Manager has no SMS routes. "
            "Run python -m messagingforge --check-setup for a read-only check."
        ) from None
    except (OSError, UnicodeError) as exc:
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
    """! @brief Authenticated client for the local Service Manager SMS API."""

    def __init__(self, token: str, base_url: str = "http://127.0.0.1:8769") -> None:
        """! @brief Initialize the instance with its dependencies.
        @param self Current instance.
        @param token SMS client credential.
        @param base_url Loopback proxy origin.
        """
        if not token or any(ch.isspace() for ch in token):
            raise ValueError("Invalid SMS client token")
        match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]+)", base_url)
        if not match:
            raise ValueError("Only a numeric 127.0.0.1 SMS proxy/tunnel endpoint is supported")
        sms_port(match.group(1))
        self._token = token
        self._base_url = base_url

    def _get(self, path: str, **params: int) -> list[dict[str, Any]]:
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

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        """! @brief Fetch recent SMS threads.
        @param self Current instance.
        @param limit Maximum number of records.
        @return Recent conversation records.
        """
        if not 1 <= limit <= 200:
            raise ValueError("limit must be 1..200")
        return self._get("/sms/conversations", limit=limit)

    def capabilities(self) -> dict[str, bool]:
        """! @brief Check SMS support and permission flags without fetching personal data.
        @param self Current instance.
        @return Supported SMS operations.
        """
        result = self._request_object("/sms/capabilities")
        keys = ("read_sms_granted", "send_sms_granted", "send_supported")
        if not all(isinstance(result.get(key), bool) for key in keys):
            raise SmsClientError("Invalid SMS capabilities response")
        return {key: result[key] for key in keys}

    def contacts(self, limit: int = 200) -> list[dict[str, Any]]:
        """! @brief Fetch a bounded list of phone contacts.
        @param self Current instance.
        @param limit Maximum number of records.
        @return Phone contact records.
        """
        if not 1 <= limit <= 200:
            raise ValueError("limit must be 1..200")
        result = self._request_object("/sms/contacts?" + urlencode({"limit": limit}))
        items = result.get("contacts")
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise SmsClientError("Invalid contacts response")
        return items

    def messages(self, thread_id: int, limit: int = 50) -> list[dict[str, Any]]:
        """! @brief Fetch history for one SMS thread.
        @param self Current instance.
        @param thread_id Android conversation identifier.
        @param limit Maximum number of records.
        @return Thread message records.
        """
        if thread_id <= 0 or not 1 <= limit <= 200:
            raise ValueError("thread_id must be positive and limit must be 1..200")
        return self._get("/sms/messages", thread_id=thread_id, limit=limit)

    def _request_object(
        self, path: str, *, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Make an authenticated JSON request without exposing sensitive responses."""
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            self._base_url + path,
            data=body,
            headers={
                "Authorization": "Bearer " + self._token,
                "Content-Type": "application/json",
            },
            method="POST" if body is not None else "GET",
        )
        try:
            with urlopen(request, timeout=8) as response:
                if response.status != 200:
                    raise SmsClientError("SMS proxy returned unexpected status")
                raw = response.read(65537)
        except HTTPError as exc:
            raise SmsClientError(f"SMS proxy HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise SmsClientError("SMS proxy unavailable; send outcome may be unknown") from exc
        if len(raw) > 65536:
            raise SmsClientError("SMS response too large")
        try:
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("Unexpected SMS response")
            return result
        except (ValueError, TypeError) as exc:
            raise SmsClientError("Invalid SMS proxy response") from exc

    def send(self, address: str, body: str, request_id: str) -> dict[str, Any]:
        """! @brief Submit once. Caller owns request ID and must not retry ambiguously.
        @param self Current instance.
        @param address Destination phone number.
        @param body Message text.
        @param request_id Stable submission identifier.
        @return Provider submission result, without a delivery guarantee.
        """
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", request_id):
            raise ValueError("Invalid SMS request ID")
        if not address or not address.strip() or len(address) > 128:
            raise ValueError("Invalid recipient")
        if not body or not body.strip() or len(body) > 4096:
            raise ValueError("SMS body must be 1..4096 characters")
        result = self._request_object(
            "/sms/send",
            payload={
                "request_id": request_id,
                "address": address,
                "body": body,
            },
        )
        if result.get("request_id") != request_id:
            raise SmsClientError("Unexpected SMS send acknowledgement")
        return result

    def send_status(self, request_id: str) -> dict[str, Any]:
        """! @brief Look up a submission without sending it again.
        @param self Current instance.
        @param request_id Stable submission identifier.
        @return Current provider status.
        """
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", request_id):
            raise ValueError("Invalid SMS request ID")
        return self._request_object("/sms/send/status?" + urlencode({"request_id": request_id}))
