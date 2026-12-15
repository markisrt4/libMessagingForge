"""! @brief Privacy-preserving connectivity check for the ORC SMS bridge."""

from __future__ import annotations

import argparse
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from messagingforge.orc_sms import (
    OrcSmsClient,
    SmsClientError,
    token_from_service_manager_env,
)

from .options import add_connection_arguments


def check_setup(port: int = 8769, config_path: Path | None = None) -> int:
    """! @brief Probe capabilities only; never fetch contacts, conversations, or messages.
    @param port Loopback proxy port.
    @param config_path Optional private token file.
    @return Diagnostic exit code.
    """
    endpoint = f"http://127.0.0.1:{port}"
    print(f"SMS endpoint: {endpoint} (local machine only)")
    try:
        token = token_from_service_manager_env(config_path)
    except SmsClientError as exc:
        print("SMS configuration:", exc)
        # A missing credential should not prevent a safe listener check. Do not
        # send pairing/admin credentials or follow redirects to another host.
        connection = HTTPConnection("127.0.0.1", port, timeout=3)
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
        flags = OrcSmsClient(token, endpoint).capabilities()
    except (SmsClientError, ValueError) as exc:
        print("SMS capabilities check failed:", exc)
        return 1
    print("Authenticated SMS proxy: connected")
    print("Android SMS read permission:", "granted" if flags["read_sms_granted"] else "missing")
    print("Android SMS send permission:", "granted" if flags["send_sms_granted"] else "missing")
    print("Contacts, conversations, and messages were not requested. No SMS was sent.")
    return 0


def main() -> int:
    """! @brief Run the client and report its exit status.
    @return Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Check ORC SMS connectivity without displaying SMS content"
    )
    add_connection_arguments(parser)
    parser.add_argument(
        "--import-token-from-ssh",
        metavar="HOST_ALIAS",
        help="Import only the phone's SMS token via a configured SSH host alias",
    )
    parser.add_argument(
        "--check-phone-via-ssh",
        metavar="HOST_ALIAS",
        help="Check both phone SMS authentication hops over SSH, without personal data",
    )
    parser.add_argument("--thread-id", type=int, help="Also verify access to a specific thread")
    parser.add_argument(
        "--check-setup",
        action="store_true",
        help="Check local configuration and SMS capabilities without personal data",
    )
    args = parser.parse_args()
    if args.check_phone_via_ssh:
        if args.import_token_from_ssh or args.check_setup or args.thread_id is not None:
            parser.error("--check-phone-via-ssh cannot be combined with other checks or import")
        from messagingforge.ssh_setup import check_phone_sms

        try:
            report = check_phone_sms(args.check_phone_via_ssh)
        except SmsClientError as exc:
            print("Phone SMS check failed:", exc)
            return 1
        print("Phone Termux proxy (credential from phone config):", report["proxy_http"])
        print("Phone Android gateway (credential available to Termux):", report["android_http"])
        print("Android credential source:", report["android_credential_source"])
        print("No credentials or response bodies displayed. No SMS was sent.")
        return 0 if report["proxy_http"] == report["android_http"] == 200 else 1
    if args.import_token_from_ssh:
        if args.check_setup or args.thread_id is not None or args.config is None:
            parser.error(
                "--import-token-from-ssh requires --config and cannot be combined with checks"
            )
        from messagingforge.ssh_setup import import_sms_token

        try:
            import_sms_token(args.import_token_from_ssh, args.config)
        except SmsClientError as exc:
            print("SMS credential import failed:", exc)
            return 1
        print("SMS client credential saved privately. No SMS was requested or sent.")
        return 0
    if args.check_setup:
        if args.thread_id is not None:
            parser.error("--check-setup cannot be combined with --thread-id")
        return check_setup(args.port, args.config)
    try:
        client = OrcSmsClient(
            token_from_service_manager_env(args.config), f"http://127.0.0.1:{args.port}"
        )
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
