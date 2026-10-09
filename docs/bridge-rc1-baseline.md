# Android Bridge baseline for SMS integration

Use `markisrt4/openroadcode-android-bridge` branch **`review/companion-sdr-integration`** as the current integration reference, not `main` or `orc-ui-polish`.

Verified from that branch's `app/build.gradle` and `README.md`:
- Version `1.0.0-rc.1`, versionCode `34`.
- Companion dashboard feature cards: Navigation, Automotive, Radio, Media, Environment; Runtime, Configuration, Performance, and Live Logs.
- The README explicitly states that this is an **untagged, unmerged release candidate**, not a final release.
- Android manifest still does not declare SMS permissions or an SMS service.

## Implementation constraint

SMS integration must be based on the RC1 branch's current dashboard/service architecture and must preserve the new cards. Do not port an older dashboard implementation over it. Inspect implementation classes and review notes before editing Android Bridge. Keep SMS work on a dedicated feature branch based on the verified RC1 commit; do not modify the release candidate branch without explicit approval.

## Termux checkout

```sh
cd ~/src/openroadcode-android-bridge  # adjust if your checkout has another name
git fetch origin
git switch --track origin/review/companion-sdr-integration  # first checkout only
git pull --ff-only
```

If the local branch already exists, use `git switch review/companion-sdr-integration` instead of `--track`.
