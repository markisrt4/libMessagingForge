"""Privacy-preserving connectivity check for the ORC SMS bridge."""
from __future__ import annotations

import argparse
from http.client import HTTPConnection, HTTPException

from .orc_sms import OrcSmsClient, SmsClientError, token_from_service_manager_env


def check_setup() -> int:
    """Probe capabilities only; never fetch contacts, conversations, or messages."""
    print("SMS endpoint: http://127.0.0.1:8769 (local machine only)")
    try:
        token = token_from_service_manager_env()
    except SmsClientError as exc:
        print("SMS configuration:", exc)
        # A missing credential should not prevent a safe listener check. Do not
        # send pairing/admin credentials or follow redirects to another host.
        connection = HTTPConnection("127.0.0.1", 8769, timeout=3)
        try:
            connection.request("GET", "/sms/capabilities")
            status = connection.getresponse().status
            if status == 401:
                print("Local HTTP endpoint: authentication required; SMS support is unverified.")
            elif status == 404:
                print("Local HTTP endpoint: SMS capabilities route not found.")
            elif status == 503:
                print("Local HTTP endpoint: SMS proxy unavailable or disabled.")
            else:
                print("Local HTTP endpoint: responded; authenticated SMS support is unverified.")
        except (OSError, HTTPException):
            print("Local HTTP endpoint: unavailable.")
        finally:
            connection.close()
        return 1
    try:
        flags = OrcSmsClient(token).capabilities()
    except (SmsClientError, ValueError) as exc:
        print("SMS capabilities check failed:", exc)
        return 1
    print("Authenticated SMS proxy: connected")
    print("Android SMS read permission:", "granted" if flags["read_sms_granted"] else "missing")
    print("Android SMS send permission:", "granted" if flags["send_sms_granted"] else "missing")
    print("Contacts, conversations, and messages were not requested. No SMS was sent.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Check ORC SMS connectivity without displaying SMS content")
    parser.add_argument("--thread-id", type=int, help="Also verify access to a specific thread")
    parser.add_argument("--check-setup", action="store_true",
                        help="Check local configuration and SMS capabilities without personal data")
    args = parser.parse_args()
    if args.check_setup:
        if args.thread_id is not None:
            parser.error("--check-setup cannot be combined with --thread-id")
        return check_setup()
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
