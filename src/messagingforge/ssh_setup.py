"""! @brief Explicit one-time SMS client token import over an existing SSH connection.

SSH owns host verification and authentication. No Android, admin, or pairing
credential is copied. Never print captured SSH output or exception details.
"""

import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

from .orc_sms import SmsClientError

# Run on the phone; standalone so TechForge need not be installed in SSH's cwd.
_REMOTE_SCRIPT = r"""
import os, pathlib, re, sys
try:
    root = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
    guided = root / "openroadcode/service-manager/sms-client-token"
    if guided.exists():
        if guided.is_symlink() or guided.stat().st_mode & 0o077:
            raise ValueError()
        value = guided.read_text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", value):
            raise ValueError()
        sys.stdout.write(value)
        sys.exit(0)
    path = pathlib.Path.home() / '.config/openroadcode/service-manager/env'
    if path.stat().st_mode & 0o077:
        raise ValueError()
    values = []
    for line in path.read_text().splitlines():
        match = re.fullmatch(r"\s*(?:export\s+)?OPENROADCODE_SMS_TOKEN\s*=\s*['\"]?([A-Za-z0-9_\-]+)['\"]?\s*", line)
        if match:
            values.append(match.group(1))
    if len(values) != 1 or not 1 <= len(values[0]) <= 256:
        raise ValueError()
except Exception:
    sys.exit(1)
sys.stdout.write(values[0])
"""


def _run_ssh(host_alias: str, script: str) -> subprocess.CompletedProcess[bytes]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", host_alias):
        raise SmsClientError("Use a configured SSH host alias, without options or a username")
    command = [
        "ssh",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "LogLevel=ERROR",
        "--",
        host_alias,
        "python -c " + shlex.quote(script),
    ]
    try:
        result = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        raise SmsClientError(
            "SSH check unavailable; verify SSH key login to Termux first"
        ) from None
    return result


def import_sms_token(host_alias: str, destination: Path) -> None:
    """! @brief Import into a new mode-0600 file; refuse replacement of any existing file.
    @param host_alias Configured SSH host for the phone.
    @param destination Private output file for the SMS credential.
    """
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", host_alias):
        raise SmsClientError("Use a configured SSH host alias, without options or a username")
    if destination.exists() or destination.is_symlink():
        raise SmsClientError("Destination already exists; choose a new private token file")
    result = _run_ssh(host_alias, _REMOTE_SCRIPT)
    if result.returncode != 0 or not re.fullmatch(rb"[A-Za-z0-9_-]{1,256}", result.stdout):
        raise SmsClientError(
            "SSH import failed; verify key login and the phone's private SMS client configuration"
        ) from None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"OPENROADCODE_SMS_TOKEN=" + result.stdout + b"\n")
    except OSError:
        raise SmsClientError("Cannot create a new private SMS token file") from None


_PHONE_CHECK_SCRIPT = r"""
import http.client, json, os, pathlib, re

def private_text(path):
    try:
        if path.is_symlink() or path.stat().st_mode & 0o077:
            return ''
        return path.read_text()
    except Exception:
        return ''

def env_token(text, key):
    pattern = r"\s*(?:export\s+)?" + key + r"\s*=\s*['\"]?([A-Za-z0-9_\-]+)['\"]?\s*"
    matches = [match.group(1) for line in text.splitlines()
               if (match := re.fullmatch(pattern, line))]
    return matches[0] if len(matches) == 1 else ''

def probe(port, token):
    if not token:
        return 'no credential'
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
    try:
        connection.request('GET', '/sms/capabilities', headers={'Authorization': 'Bearer ' + token})
        return connection.getresponse().status
    except Exception:
        return 'unavailable'
    finally:
        connection.close()

root = pathlib.Path(os.environ.get('XDG_CONFIG_HOME') or pathlib.Path.home() / '.config')
text = private_text(root / 'openroadcode/service-manager/env')
external = env_token(text, 'OPENROADCODE_SMS_TOKEN')
internal = env_token(text, 'OPENROADCODE_ANDROID_SMS_TOKEN')
source = 'env override' if internal else 'provisioned file'
guided = private_text(root / 'openroadcode/service-manager/sms-client-token').strip()
if guided:
    external = guided
    internal = private_text(root / 'openroadcode/service-manager/android-sms-token').strip()
    source = 'guided connection'
elif not internal:
    internal = private_text(root / 'openroadcode/service-manager/android-sms-token').strip()
if not internal:
    source = 'missing'
# Only bounded status values are emitted. No bodies, credentials or personal data.
print('ORC_SMS_STATUS_V1:' + json.dumps({'proxy_http': probe(8769, external),
                  'android_http': probe(8773, internal),
                  'android_credential_source': source}))
"""


def check_phone_sms(host_alias: str) -> dict[str, Any]:
    """! @brief Check both phone-side authentication hops without exporting credentials.
    @param host_alias Configured SSH host for the phone.
    @return Sanitized connectivity report.
    """
    result = _run_ssh(host_alias, _PHONE_CHECK_SCRIPT)
    if result.returncode == 255:
        raise SmsClientError(
            "SSH connection or key authentication failed (exit 255). "
            "Verify: ssh -o BatchMode=yes -o StrictHostKeyChecking=yes HOST_ALIAS true"
        ) from None
    if result.returncode != 0:
        raise SmsClientError(
            f"Phone-side Python command failed (exit {result.returncode}). "
            "Verify Python is available in a noninteractive SSH session. "
            "Captured output was withheld."
        ) from None
    try:
        if len(result.stdout) > 64 * 1024:
            raise ValueError()
        prefix = b"ORC_SMS_STATUS_V1:"
        reports = [
            line[len(prefix) :] for line in result.stdout.splitlines() if line.startswith(prefix)
        ]
        if len(reports) != 1 or len(reports[0]) > 1024:
            raise ValueError()
        data = json.loads(reports[0])
        if not isinstance(data, dict) or set(data) != {
            "proxy_http",
            "android_http",
            "android_credential_source",
        }:
            raise ValueError()
        for key in ("proxy_http", "android_http"):
            value = data[key]
            if not (
                (type(value) is int and 100 <= value <= 599)
                or value in ("no credential", "unavailable")
            ):
                raise ValueError()
        if data["android_credential_source"] not in (
            "env override",
            "provisioned file",
            "guided connection",
            "missing",
        ):
            raise ValueError()
        return data
    except (ValueError, TypeError, UnicodeError):
        raise SmsClientError(
            "SSH command completed, but no single valid SMS status report was found. "
            "Captured output was withheld."
        ) from None
