# Android Bridge discovery

Inspected the Android Bridge repository's default-branch `app/src/main/AndroidManifest.xml`, `app/build.gradle`, and `README.md`.

- The manifest currently declares no `SEND_SMS`, `RECEIVE_SMS`, or `READ_SMS` permissions.
- The app targets Android API 34 and requires Java 17.
- Existing services include sensors, Bluetooth SPP, simulated vehicle, RTL-SDR, camera, and playback audio; no SMS service is declared.
- The README documents multiple HTTP service ports and a separately paired remote service-manager client. That does **not** establish that an authenticated inbound SMS API exists.

## Required before phone implementation

1. Inspect the actual current service and pairing implementation on the intended Android Bridge development branch (not only default-branch documentation).
2. Validate Android runtime permission behavior on the Samsung device, including whether Bridge can coexist with the default SMS handler for the desired features.
3. Specify a dedicated authenticated SMS endpoint with idempotent send requests and bounded event replay.
4. Design opt-in consent, contact privacy, redacted logging, and rate limits.

No SMS permissions, network listener, or SMS sending code has been added to Android Bridge.
