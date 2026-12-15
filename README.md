# libMessagingForge

A Python library for representing messages and integrating SMS with OpenRoadCode.
The optional Linux desktop client reads conversations and contacts through the
ORC Service Manager, keeps drafts in memory and asks before submitting an SMS.

## Install from a checkout

Use Python 3.11 or newer. The core has no third-party runtime dependencies.
For the desktop client, install Tk for your interpreter (Debian package
`python3-tk`) and use a graphical session.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

This installs only the library in `src/messagingforge/`. To add the CLI and
desktop client to the same environment, install the applications separately.

```sh
python -m pip install -e products/messagingforge-apps
messagingforge --help
```

## Use the library

```python
from messagingforge import DeliveryState, Message, MessageDirection

message = Message(
    id="local-1",
    account_id="personal",
    peer="+12025550123",
    body="On my way",
    direction=MessageDirection.OUTBOUND,
    state=DeliveryState.QUEUED,
    timestamp_ms=1750000000000,
)
```

Constructing a message performs no I/O. See the [interface guide](docs/interfaces.md)
for transport semantics and the separate ORC client API.

## Upgrading from techforge-messaging

Install the new distribution and replace `techforge_messaging` imports with
`messagingforge`. After installing the apps, use `messagingforge` and
`messagingforge-desktop` in place of the previous Python module commands. The old Python namespace is no longer
provided. Existing private token files can stay in place. Pass their paths via
`--config` as before. No credentials are migrated automatically.

## Development

See [Contributing](CONTRIBUTING.md) for the Forge checks and test setup.
The [Android Bridge discovery notes](docs/android-bridge-discovery.md) and
[original milestone](docs/milestone-01-sms-roundtrip.md) describe early design work.

## Desktop SMS client

The first desktop interface is implemented in `messagingforge_apps.desktop` using
Python's standard Tkinter GUI. It shows up to 200 conversations, and up to 200
messages in the selected thread. The viewer uses the independently authenticated
local ORC SMS proxy at `127.0.0.1:8769`. Sending requires the separate Send SMS
action and explicit transmission confirmation; choosing a recipient only opens a draft.

On a Debian desktop with access to the **same local ORC Service Manager**
and its private `~/.config/openroadcode/service-manager/env` token:

```bash
sudo apt install python3-tk
messagingforge-desktop
```

For Termux X11, install a Python build with Tkinter support and start an X11
session before launching. The default ORC proxy is loopback-only from the
client's perspective; running the viewer on a different Linux machine requires
the [SSH tunnel setup](docs/linux-vm-sms.md#connect-through-an-existing-ssh-login).
Both SMS services retain their loopback endpoints.

For headless smoke testing, continue using `messagingforge`.
The new contact picker still needs manual verification on Termux X11.

### Linux VM pairing and SMS

Pairing ORC Companion on the phone to a Linux VM authorizes the phone to control
that VM's runtime. It does not connect MessagingForge on the VM to the phone's SMS
gateway or grant SMS access. The current Linux Service Manager does not implement
the SMS routes. Installing it or copying its administrator/pairing credential
into MessagingForge's configuration does not enable SMS.

For a read-only setup check that does not fetch contacts or messages:

```sh
messagingforge --check-setup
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
python -m unittest discover -s tests -v
messagingforge-desktop
```

Picker GUI tests skip explicitly when no display is available; pure recipient
search tests do not need Tk or a network. See
[device verification](docs/contact-picker-verification.md) for installation and
manual checks, including the Android Simple-mode Contacts permission fix.
