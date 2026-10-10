"""Privacy-preserving connectivity check for the ORC SMS bridge."""
from __future__ import annotations

import argparse

from .orc_sms import OrcSmsClient, SmsClientError, token_from_service_manager_env


def main() -> int:
    parser = argparse.ArgumentParser(description="Check ORC SMS connectivity without displaying SMS content")
    parser.add_argument("--thread-id", type=int, help="Also verify access to a specific thread")
    args = parser.parse_args()
    try:
        client = OrcSmsClient(token_from_service_manager_env())
        conversations = client.conversations()
        print("SMS proxy: connected")
        print("Conversations returned:", len(conversations))
        if args.thread_id is not None:
            messages = client.messages(args.thread_id)
            print("Thread messages returned:", len(messages))
    except (SmsClientError, ValueError) as exc:
        print("SMS proxy test failed:", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
