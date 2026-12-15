# Messaging interfaces

Import the stable core from `messagingforge`. It has no dependency on Tk, SSH
or a running phone. A frozen `Message` holds its provider ID, account, peer,
text, direction, delivery state and a nonnegative Unix timestamp in milliseconds.
The ID, account and peer must be nonempty.

## Provider contract

Implement `MessagingTransport.send` with keyword arguments `account_id`,
`peer`, `body` and `idempotency_key`. Obtain user authorization before
calling it. Keep the key stable for one logical message. A request ID records
submission. Only a provider delivery report establishes delivery.

`receive(after_cursor=...)` returns inbound messages and an opaque continuation
cursor. Start with None and persist the returned value after processing the batch.

## ORC SMS bridge

`messagingforge.orc_sms.OrcSmsClient` exposes the bridge's thread-based API.
It does not implement cursor-based receive. Use `conversations`, `messages`,
`contacts` and `capabilities` for reads. After explicit confirmation, submit
with `send(address, body, request_id)`. Check `send_status(request_id)` before
considering another submission after a timeout.

Use an SMS client token and a loopback endpoint. Keep credentials, contact
details and message contents out of logs. See [VM setup](linux-vm-sms.md)
for SSH forwarding and read-only checks.
