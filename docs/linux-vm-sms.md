# Linux VM SMS: current support and safe checks

The supported SMS path on these feature branches is:

```text
TechForge in Termux X11
  -> authenticated Termux Service Manager at 127.0.0.1:8769
  -> authenticated Android SMS gateway at 127.0.0.1:8773
```

Both loopback addresses refer to the machine running that component. On a VM,
`127.0.0.1` is the VM, not the Android phone.

## What successful pairing establishes

When ORC Companion on the phone pairs with a Linux VM, the Linux Service Manager
issues a runtime-control client credential. Companion stores that credential in
its private Android runtime settings; the VM stores the client's token hash.
The credential authorizes runtime control and is separate from SMS credentials.
It does not establish a reverse tunnel or SMS forwarding channel.

The Linux installer stores the system Service Manager environment at
`/etc/openroadcode/service-manager.env`, under a dedicated service account.
TechForge currently reads the separate SMS client credential from
`~/.config/openroadcode/service-manager/env`, the Termux deployment location.
An absent file on a VM is therefore expected with ordinary runtime pairing.
Do not create an empty file, change system credential permissions, or copy the
administrator/pairing token to satisfy this error.

The Linux Service Manager has no `/sms/*` handlers. The Termux SMS proxy has an
explicit route allowlist and forwards only to the phone's `127.0.0.1:8773` using
the distinct Android credential. The provisioning endpoint is local-only.
Pointing the existing proxy at a LAN address is not supported.

## Run on the Linux VM

From the TechForge repository:

```sh
git switch feature/android-sms-bridge
git pull --ff-only
python -m techforge_messaging --check-setup
systemctl is-active openroadcode-service-manager
```

Share just this output. These checks do not print configuration values, contact
names, phone numbers, or messages. `--check-setup` returning 1 and `is-active`
returning a nonzero status are expected when setup is incomplete or the service
is inactive. The systemd check does not start, stop, or install anything.

With private SMS configuration present, the setup check requests authenticated
capabilities and validates the expected boolean fields. Missing SMS read/send
permissions are shown as missing, without reading messages. This does not test
Contacts permission, which has no flag in the current capabilities response.

With configuration missing or unreadable, the check probes the same capabilities
route without credentials and prints only a bounded status explanation. A 401
proves only that a local HTTP listener requires authentication; it does not prove
that SMS routes exist. A 404 means the route was not found; a 503 means the proxy
is unavailable or disabled. No response body is printed and redirects are not
followed on this unauthenticated probe.

## Remaining VM support work

VM SMS needs an explicitly approved secure path to the phone's Termux SMS proxy,
plus the separate SMS client credential. An authenticated tunnel could preserve
the existing loopback listeners; using runtime pairing for SMS instead would
require a defined reverse transport and explicit SMS grants. Neither is wired
by the current pairing flow. Agree on that connection design before changing
listeners, authentication, installers, or public APIs.

Once that path exists, device validation must cover Contacts permission denied
and granted, conversations, opening history, drafts, and phone disconnection.
No real SMS transmission is needed for those checks. Build success and mocked
tests do not establish end-to-end connectivity between the user's VM and phone.
