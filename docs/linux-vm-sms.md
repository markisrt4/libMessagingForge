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

## Connect through an existing SSH login

Use an SSH host alias named `orc-phone` below, or substitute your existing alias.
The alias must select the phone's Termux user, address, SSH port (normally 8022),
and key. If you normally type a full SSH command, add its settings as a `Host`
entry in `~/.ssh/config`, for example:

```sshconfig
Host orc-phone
    HostName YOUR_PHONE_ADDRESS
    User YOUR_TERMUX_USER
    Port 8022
    IdentityFile ~/.ssh/id_ed25519
```

Use your actual existing values and key path. Verify the host fingerprint with
the phone on the first connection; do not disable host-key checking. The importer
requires working key authentication (`BatchMode=yes`). If your existing login
uses a password, first authorize an SSH key with the normal `ssh-copy-id` flow;
never place the password in these commands. The phone must already have its
working Termux SMS setup: SMS explicitly enabled, a distinct SMS client token in
its private Service Manager env file, and the Android credential provisioned.

From the TechForge repository on the VM, verify key login and import **only** the
SMS client credential into a new private file:

```sh
git switch feature/android-sms-bridge
git pull --ff-only
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes orc-phone true
python -m techforge_messaging --import-token-from-ssh orc-phone --config "$HOME/.config/techforge-messaging/phone.env"
```

The importer reads the phone's SMS client token over SSH and writes a mode-0600
file, without printing the value. It refuses to overwrite an existing file.
It does not copy Android, pairing, admin, or provisioning credentials. SSH banner
output or an invalid/missing phone token causes failure without creating a file.
Do not copy the whole Service Manager env file or paste token values into chat.
For rotation, import to a new filename and select that file with `--config`.

In a VM terminal, start this foreground tunnel and keep the terminal open:

```sh
git switch feature/android-sms-bridge
ssh -N -T -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 127.0.0.1:18769:127.0.0.1:8769 orc-phone
```

The SSH client owns `127.0.0.1:18769` on the VM; its destination is the phone's
`127.0.0.1:8769`. The VM's existing Service Manager continues using 8769. The
Android SMS gateway remains at 127.0.0.1:8773 on the phone. Stop the tunnel with
Ctrl+C. The app never starts SSH automatically or restarts an uncertain SMS send.
`ExitOnForwardFailure` catches a local port conflict; it does not prove the
phone's proxy is reachable. Run the capability check to establish that.

In another terminal, verify the socket binding and authenticated capabilities:

```sh
git switch feature/android-sms-bridge
ss -ltn 'sport = :18769'
python -m techforge_messaging --port 18769 --config "$HOME/.config/techforge-messaging/phone.env" --check-setup
```

The listening address must be `127.0.0.1:18769`, never `0.0.0.0` or a LAN address.
Do not enable SSH's `-g` option or change the SMS listeners to a network address.
If 18769 is occupied, choose a free local port and use it consistently in both
`-L` and `--port`. The app accepts only numeric 127.0.0.1 endpoints, ignores HTTP
proxy environment settings for SMS, and refuses redirects so bearer credentials
cannot follow an endpoint redirect.

Once the capability check succeeds, open the desktop client:

```sh
git switch feature/android-sms-bridge
python -m techforge_messaging.desktop --port 18769 --config "$HOME/.config/techforge-messaging/phone.env"
```

Verify Contacts permission denied and granted, conversations, opening history,
drafts, and phone disconnection. No real SMS transmission is needed. If the tunnel
closes, the app reports the proxy unavailable; reconnect it and use Refresh.
Never retry a real send automatically after connection loss.

Focused automated checks (synthetic data and a loopback HTTP server):

```sh
git switch feature/android-sms-bridge
python -m unittest discover -s tests -p test_tunnel.py -v
python -m unittest discover -s tests -p test_setup.py -v
python -m unittest discover -s tests -p test_orc_sms.py -v
```

These checks cover authentication on an alternate local port, proxy/redirect
rejection, token-only import, private file permissions, and sanitized failures.
They do not establish connectivity between your actual VM and phone.

## Distinguish HTTP 401 on either authentication hop

TCP reachability does not validate a credential. The Termux proxy returns 401
both when it rejects the client token and when Android rejects the proxy's
upstream token. Run this from the VM; the SSH alias remains `orc-phone`:

```sh
git switch feature/android-sms-bridge
git pull --ff-only
python -m techforge_messaging --check-phone-via-ssh orc-phone
python -m techforge_messaging --port 18769 --config "$HOME/.config/techforge-messaging/phone.env" --check-setup
```

The SSH check reads the phone's private SMS configuration and performs only
`GET /sms/capabilities` to 127.0.0.1:8769 and 127.0.0.1:8773 on the phone.
It prints bounded HTTP statuses, availability, and whether the Android credential
came from the explicit env override or the provisioned file. Credentials remain
on the phone; this operation does not import or replace the VM token.

- Both phone checks return 200, but the VM tunnel check returns 401: confirm the
  desktop/check uses the same tunnel port and token file. Import the current SMS
  token into a **new** filename and use that file; existing files are preserved.
- Direct Android check returns 401: the Android credential available to Termux
  does not match the current app credential. Re-provision via Advanced mode's
  **Provision SMS to Termux**. An `env override` takes precedence over the
  provisioned file; provisioning alone cannot change an outdated override.
- Direct Android returns 200 but the phone proxy returns 401: the running Service
  Manager may have stale or different client/upstream configuration. The check
  reads disk, not the running process environment. Restart the Termux Service
  Manager to reload its intended configuration, then repeat both checks.
- `unavailable` means no usable HTTP response; `no credential` means the private
  configuration/file needed for that hop was not available. Neither is evidence
  of an authentication failure.

Do not share token files or their contents. Share only the diagnostic output.
The check does not establish Contacts permission, SMS delivery, or the actual
running process's environment. Device lifecycle validation remains required.

### When the SSH diagnostic itself fails

The phone checker now frames its status report separately from login-shell
output. Login banners are ignored rather than printed. SSH exit 255 is reported
as a connection/key-authentication failure; other nonzero exits identify a failed
phone-side Python command. A successful SSH exit without one valid framed report
is a separate error. Captured stdout/stderr are withheld in every failure case.
Update TechForge and repeat `--check-phone-via-ssh orc-phone`; share only its
sanitized output. Failure of this diagnostic does not identify which SMS
credential caused a separate HTTP 401.

Regression checks for framing, banners, duplicate reports and sanitized failures:

```sh
git switch feature/android-sms-bridge
python -m unittest discover -s tests -p test_phone_check.py -v
python -m unittest discover -s tests -p test_setup.py -v
```

## Guided phone setup replaces manual provisioning

Update ORC Companion and the phone's Termux Service Manager feature branches,
then use **Connection setup → Messages → Connect messaging** in Simple mode.
Approve the SMS-specific browser page on the phone and return to Companion for
verified completion. No provisioning token or Advanced mode is required. An
existing connection can be repaired with the same button.

A successful guided connection stores a private `sms-client-token` alongside
`android-sms-token`. These approved settings supersede legacy env values. The
updated SSH importer automatically selects this client token; diagnostics report
`guided connection` and use the corresponding saved Android token. They still
never print credentials. Runtime pairing and the VM's SSH tunnel remain separate.

After the phone reports a verified connection, update TechForge on the VM. Using
the actual phone alias `S26Ultra` and keeping the tunnel running:

```sh
git switch feature/android-sms-bridge
git pull --ff-only
python -m techforge_messaging --check-phone-via-ssh S26Ultra
python -m techforge_messaging --import-token-from-ssh S26Ultra --config "$HOME/.config/techforge-messaging/phone-guided.env"
python -m techforge_messaging --port 18769 --config "$HOME/.config/techforge-messaging/phone-guided.env" --check-setup
python -m techforge_messaging.desktop --port 18769 --config "$HOME/.config/techforge-messaging/phone-guided.env"
```

Choose a new filename if `phone-guided.env` exists; existing files are deliberately
not overwritten. The importer transfers only the SMS client credential over SSH.
The old manual provisioning instructions above apply only to legacy setups.
Device testing of the guided flow, including browser cancellation and activity
recreation, remains necessary. No SMS transmission is required.
