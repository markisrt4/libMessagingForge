# Recipient picker and Android Contacts verification

For MessagingForge commands, follow the [installation steps](../README.md) and activate the virtual environment first.

No part of this procedure requires sending an SMS. Use synthetic contacts where
possible and keep phone numbers, messages, credentials, and contact dumps out of
shared output and screenshots.

## Android Bridge: install the exact feature build

From the Android Bridge repository in Termux:

```sh
git switch feature/sms-messaging-bridge
git pull --ff-only
git rev-parse HEAD
development/termux/install_latest_apk.sh
```

Expected permission-fix commit: `ef6397b67bc12070ebfba57d6b4f8dd92e9e163d`.
PR #15 (main into this feature branch) is already merged; no further merge is
needed. The installer selects the current branch and exact HEAD, waits for its
GitHub Actions build, and opens Android's package installer. Confirm Install or
Update on the phone. Check the installed app version includes `+ef6397b`.

1. Open ORC Companion in **Simple mode**, open Configuration's SMS/messages
   section, and confirm **Allow contacts lookup** is visible without Advanced.
2. With Contacts permission denied in Android app settings, tap that action and
   deny the request. Confirm the card reports missing/denied Contacts permission.
   The SMS gateway should remain usable and MessagingForge manual entry should work.
3. Tap **Allow contacts lookup** again and grant permission. If Android no longer
   prompts after repeated denials, grant Contacts in Android app settings.
   Confirm the card reports Contacts permission granted.
4. Reopen MessagingForge's New Message dialog (each opening reloads contacts), search
   a known test contact, and confirm the names and all returned numbers appear.
   The API is capped at 200 phone entries. Refresh conversations separately to
   refresh their contact labels.
5. Toggle Simple/Advanced and reopen the SMS/messages card. Confirm permission
   status persists and the action remains visible in Simple mode.

## MessagingForge: compact display checks

From the MessagingForge repository with Termux X11 running:

```sh
python -m unittest discover -s tests -v
python -m messagingforge.desktop
```

- Resize the window to 600×350 and open New Message. Confirm the search field,
  scrollable two-line rows, both recipient actions, and Cancel remain reachable.
- Search mixed-case names, partial numbers, and formatted international numbers.
  Use a test contact with two numbers and two test contacts with the same name;
  select each number explicitly and confirm the draft has the intended recipient.
- Enter a manual number and a short code. Confirm **Use typed number** works even
  without matches; typing a name alone cannot open a draft. Search edits must
  clear an earlier row selection. Test Down/Enter, double-click, and Escape.
- Close/reopen while contacts are loading; an old result must not replace the
  new picker's choices. Verify manual entry with the gateway unavailable.
- Confirm existing drafts survive opening/cancelling the picker. Selecting a
  recipient creates/opens a draft only. Do not press Send SMS during this check.

Automated GUI tests use synthetic contacts and never instantiate a real SMS
client. They require a display and report skips when unavailable. Real Android
installation, permission prompts, and Termux rendering require device verification.
