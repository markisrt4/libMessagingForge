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

SMS conversations, message history, drafts, Android contact lookup, and explicitly
confirmed SMS sends are implemented on the Android SMS bridge feature branch.

## Desktop SMS client

The first desktop interface is implemented in `techforge_messaging.desktop` using
Python's standard Tkinter GUI. It shows up to 200 conversations, and up to 200
messages in the selected thread. The viewer uses the independently authenticated
local ORC SMS proxy at `127.0.0.1:8769`. Sending requires the separate Send SMS
action and explicit transmission confirmation; choosing a recipient only opens a draft.

On a Debian desktop with access to the **same local ORC Service Manager**
and its private `~/.config/openroadcode/service-manager/env` token:

```bash
git switch feature/android-sms-bridge
sudo apt install python3-tk
python3 -m techforge_messaging.desktop
```

For Termux X11, install a Python build with Tkinter support and start an X11
session before launching. The default ORC proxy is loopback-only from the
client's perspective; running the viewer on a different Linux machine requires
the [SSH tunnel setup](docs/linux-vm-sms.md#connect-through-an-existing-ssh-login).
Both SMS services retain their loopback endpoints.

For headless smoke testing, continue using `python -m techforge_messaging`.
The new contact picker still needs manual verification on Termux X11.

### Linux VM pairing and SMS

Pairing ORC Companion on the phone to a Linux VM authorizes the phone to control
that VM's runtime. It does not connect TechForge on the VM to the phone's SMS
gateway or grant SMS access. The current Linux Service Manager does not implement
the SMS routes. Installing it or copying its administrator/pairing credential
into TechForge's configuration does not enable SMS.

For a read-only setup check that does not fetch contacts or messages:

```sh
git switch feature/android-sms-bridge
git pull --ff-only
python -m techforge_messaging --check-setup
```

The command checks the local SMS configuration and requests only
`GET /sms/capabilities` at `127.0.0.1:8769` by default. Use `--port` and
`--config` for a local SSH tunnel and a private SMS token file. It returns 1 when authenticated SMS
support cannot be verified, including when configuration is missing. It never
prints credentials or response bodies. See [Linux VM SMS tunnel setup and checks](docs/linux-vm-sms.md).

## Searchable recipient picker

**New Message** opens a resizable contact list sized to the current display and
window. Search names (case insensitive) or numbers (with or without spaces,
parentheses, dots, and dashes). Each row displays a name and its full number;
duplicate names and multiple numbers remain separate choices. Long rows can be
scrolled horizontally. Choose **Use selected**, double-click a row, or press Down
from search and then Enter in the list. No row is selected automatically.

For a manual recipient or SMS short code, type the number and choose **Use typed
number** or press Enter in the search field. Names cannot be used as manual
numbers. Editing search clears the previous selection. Escape or Cancel closes
the picker without changing the draft. Contacts load in the background; closed
pickers ignore late replies. Recent conversation numbers and manual entry remain
available if contact lookup fails or permission is denied.

Search covers the existing API's first **200 phone contact entries**, sorted by
Android display name, plus loaded conversation numbers. It is local filtering,
not a search of the entire Android address book. Multiple numbers count toward
the 200-entry limit. A contact outside that response can still be entered manually.
This change adds no dependencies, permissions, endpoints, or credential handling.

From this repository, run tests with an active X11 display:

```sh
git switch feature/android-sms-bridge
git pull --ff-only
python -m unittest discover -s tests -v
python -m techforge_messaging.desktop
```

Picker GUI tests skip explicitly when no display is available; pure recipient
search tests do not need Tk or a network. See
[device verification](docs/contact-picker-verification.md) for installation and
manual checks, including the Android Simple-mode Contacts permission fix.
