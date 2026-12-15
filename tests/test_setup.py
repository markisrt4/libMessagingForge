"""Setup diagnostics must not fetch or print private messaging data."""

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from messagingforge_apps.__main__ import check_setup, main

from messagingforge.orc_sms import OrcSmsClient, SmsClientError, token_from_service_manager_env


class SetupTests(unittest.TestCase):
    def test_custom_port_and_config_reach_setup_check(self):
        with (
            patch(
                "sys.argv",
                ["messagingforge", "--check-setup", "--port", "18769", "--config", "phone.env"],
            ),
            patch("messagingforge_apps.__main__.check_setup", return_value=1) as check,
        ):
            self.assertEqual(main(), 1)
            check.assert_called_once_with(18769, Path("phone.env"))

    def test_import_option_does_not_fetch_sms(self):
        with (
            patch(
                "sys.argv",
                ["messagingforge", "--import-token-from-ssh", "orc-phone", "--config", "phone.env"],
            ),
            patch("messagingforge.ssh_setup.import_sms_token") as importer,
            patch("messagingforge_apps.__main__.OrcSmsClient") as client,
            patch("sys.stdout", StringIO()),
        ):
            self.assertEqual(main(), 0)
            importer.assert_called_once_with("orc-phone", Path("phone.env"))
            client.assert_not_called()

    def test_missing_configuration_explains_pairing_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(SmsClientError) as result:
                token_from_service_manager_env(Path(directory) / "missing")
        self.assertIn("pairing does not grant SMS access", str(result.exception))
        self.assertIn("--check-setup", str(result.exception))

    def test_unreadable_and_invalid_encoding_are_sanitized(self):
        with patch.object(Path, "stat", side_effect=PermissionError("private detail")):
            with self.assertRaisesRegex(SmsClientError, "^Cannot read private SMS configuration$"):
                token_from_service_manager_env()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "env"
            path.write_bytes(b"\xff")
            path.chmod(0o600)
            with self.assertRaisesRegex(SmsClientError, "^Cannot read private SMS configuration$"):
                token_from_service_manager_env(path)

    def test_authenticated_check_requests_only_capabilities(self):
        output = StringIO()
        with (
            patch(
                "messagingforge_apps.__main__.token_from_service_manager_env",
                return_value="private-token",
            ),
            patch("messagingforge.orc_sms.urlopen") as opener,
            redirect_stdout(output),
        ):
            response = opener.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = (
                b'{"read_sms_granted":false,"send_sms_granted":false,'
                b'"send_supported":false,"private":"sensitive"}'
            )
            self.assertEqual(check_setup(), 0)
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:8769/sms/capabilities")
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(opener.call_count, 1)
        self.assertIn("read permission: missing", output.getvalue())
        self.assertNotIn("private-token", output.getvalue())
        self.assertNotIn("sensitive", output.getvalue())

    def test_missing_config_probe_is_local_and_unauthenticated(self):
        for status, expected in [
            (401, "support is unverified"),
            (404, "route not found"),
            (503, "unavailable or disabled"),
            (200, "support is unverified"),
        ]:
            with self.subTest(status=status):
                output = StringIO()
                with (
                    patch(
                        "messagingforge_apps.__main__.token_from_service_manager_env",
                        side_effect=SmsClientError("Missing configuration"),
                    ),
                    patch("messagingforge_apps.__main__.HTTPConnection") as factory,
                    redirect_stdout(output),
                ):
                    connection = factory.return_value
                    connection.getresponse.return_value.status = status
                    self.assertEqual(check_setup(), 1)
                factory.assert_called_once_with("127.0.0.1", 8769, timeout=3)
                connection.request.assert_called_once_with("GET", "/sms/capabilities")
                connection.close.assert_called_once()
                self.assertIn(expected, output.getvalue())

    def test_unavailable_endpoint_error_is_sanitized_and_closed(self):
        output = StringIO()
        with (
            patch(
                "messagingforge_apps.__main__.token_from_service_manager_env",
                side_effect=SmsClientError("Missing configuration"),
            ),
            patch("messagingforge_apps.__main__.HTTPConnection") as factory,
            redirect_stdout(output),
        ):
            factory.return_value.request.side_effect = OSError("private detail")
            self.assertEqual(check_setup(), 1)
        self.assertIn("endpoint: unavailable", output.getvalue())
        self.assertNotIn("private detail", output.getvalue())
        factory.return_value.close.assert_called_once()

    def test_capabilities_validates_schema(self):
        client = OrcSmsClient("test-token")
        for result in [
            {},
            {"read_sms_granted": "yes", "send_sms_granted": True, "send_supported": True},
        ]:
            with patch.object(client, "_request_object", return_value=result):
                with self.assertRaisesRegex(SmsClientError, "Invalid SMS capabilities response"):
                    client.capabilities()

    def test_setup_option_cannot_request_messages(self):
        with (
            patch("sys.argv", ["messagingforge", "--check-setup"]),
            patch("messagingforge_apps.__main__.check_setup", return_value=1) as check,
        ):
            self.assertEqual(main(), 1)
            check.assert_called_once_with(8769, None)
        with (
            patch("sys.argv", ["messagingforge", "--check-setup", "--thread-id", "1"]),
            patch("sys.stderr", StringIO()),
            self.assertRaises(SystemExit),
        ):
            main()
