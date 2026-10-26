"""Explicit one-time SMS client token import over an existing SSH connection.

SSH owns host verification and authentication. No Android, admin, or pairing
credential is copied. Never print captured SSH output or exception details.
"""
from pathlib import Path
import os
import re
import shlex
import subprocess

from .orc_sms import SmsClientError


# Run on the phone; standalone so TechForge need not be installed in SSH's cwd.
_REMOTE_SCRIPT = r'''
import pathlib, re, sys
try:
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
'''


def import_sms_token(host_alias: str, destination: Path) -> None:
    """Import into a new mode-0600 file; refuse replacement of any existing file."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", host_alias):
        raise SmsClientError("Use a configured SSH host alias, without options or a username")
    if destination.exists() or destination.is_symlink():
        raise SmsClientError("Destination already exists; choose a new private token file")
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "ConnectTimeout=10", "-o", "LogLevel=ERROR", "--", host_alias,
               "python -c " + shlex.quote(_REMOTE_SCRIPT)]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise SmsClientError("SSH import unavailable; verify SSH key login to Termux first") from None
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
