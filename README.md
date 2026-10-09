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
