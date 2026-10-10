# TechForge Messaging

Standalone cross-platform messaging software from M.R. TechForge.

## Goal

A common messaging experience for Linux desktops and OpenRoadCode, backed initially by the existing Android Bridge and later by optional provider integrations such as Telnyx.

## Milestone 1: SMS round trip

Prove that a Linux test client can securely request an SMS send through Android Bridge and receive an incoming SMS event in return. Validate Android SMS permissions and default-handler restrictions before committing to a specific implementation.

## Design principles

- Independent messaging core, separate from OpenRoadCode.
- Pluggable transport adapters and distinct personal/business identities.
- Explicit device pairing, authenticated requests, revocation and minimal permissions.
- User-initiated sending, with future automation requiring explicit authorization.
- Local-first data handling and tests before merging feature branches.

## Status

Project initialization. No SMS functionality implemented or tested yet.

## Desktop SMS viewer (read-only preview)

The first desktop interface is implemented in `techforge_messaging.desktop` using
Python's standard Tkinter GUI. It shows up to 200 conversations, and up to 200
messages in the selected thread. The viewer uses the independently authenticated
local ORC SMS proxy at `127.0.0.1:8769`; it does not send SMS.

On a Debian desktop with access to the **same local ORC Service Manager**
and its private `~/.config/openroadcode/service-manager/env` token:

```bash
sudo apt install python3-tk
python3 -m techforge_messaging.desktop
```

For Termux X11, install a Python build with Tkinter support and start an X11
session before launching. The default ORC proxy is loopback-only from the
client's perspective; running the viewer on a different Linux machine requires
a separately designed authenticated tunnel, **not** changing the proxy to an
unprotected LAN endpoint.

For headless smoke testing, continue using `python -m techforge_messaging`.
The GUI has not yet been manually validated on KDE or Termux X11.
