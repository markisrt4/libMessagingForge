# Milestone 01: Android SMS round trip

## Objective

From a Linux VM, send a user-confirmed SMS via the existing Android Bridge app, then receive a reply event in the Linux client.

## Discovery before implementation

1. Inspect the Android Bridge repository's actual networking, pairing, authentication, and lifecycle interfaces.
2. Determine whether Android SMS send/receive permissions can be used without becoming the default SMS handler on the target Android version.
3. Identify LAN connectivity and trust boundaries between the Debian VM and phone.
4. Decide how to handle Android background restrictions and message delivery acknowledgments.

## Proposed minimal contract (subject to discovery)

- Outbound: authenticated request with recipient, message text, and idempotency key.
- Inbound: authenticated message event with sender, timestamp, body, and unique event identifier.
- Result: distinguish accepted-for-send from carrier delivery; do not claim delivered prematurely.
- Errors: explicit permission denied, disconnected, rate-limited, and send-failed states.

## Security and privacy

- No unauthenticated network endpoint or SMS-triggered remote commands.
- Require explicit user action for sends; prevent duplicate sends on retries.
- Do not print phone numbers or message bodies to default logs.
- Pair clients and support credential revocation.
- Use test contacts and opt-in before sending real SMS.

## Acceptance criteria

- Document Android permission behavior observed on a real device.
- Demonstrate Linux-to-phone send and phone-to-Linux receive.
- Verify reconnect behavior and duplicate event handling.
- Provide automated tests for transport contract and error paths.

No implementation or tests have been completed yet.
