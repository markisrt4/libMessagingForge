"""Phone authentication diagnostics use synthetic credentials and no real SMS."""

import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from messagingforge_apps.__main__ import main

from messagingforge.orc_sms import SmsClientError
from messagingforge.ssh_setup import _PHONE_CHECK_SCRIPT, check_phone_sms


class PhoneCheckTests(unittest.TestCase):
    def run_remote(self, override=False, guided=False):
        output = StringIO()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / ".config/openroadcode/service-manager"
            config.mkdir(parents=True)
            env = config / "env"
            env.write_text(
                "OPENROADCODE_SMS_TOKEN=synthetic-client\n"
                + ("OPENROADCODE_ANDROID_SMS_TOKEN=synthetic-override\n" if override else "")
            )
            env.chmod(0o600)
            token = config / "android-sms-token"
            token.write_text("synthetic-provisioned")
            token.chmod(0o600)
            if guided:
                client = config / "sms-client-token"
                client.write_text("guided-client-" + "k" * 32)
                client.chmod(0o600)
            proxy, android = Mock(), Mock()
            proxy.getresponse.return_value.status = 401
            android.getresponse.return_value.status = 200
            with (
                patch("pathlib.Path.home", return_value=root),
                patch.dict("os.environ", {"XDG_CONFIG_HOME": str(root / ".config")}),
                patch("http.client.HTTPConnection", side_effect=[proxy, android]) as connections,
                redirect_stdout(output),
            ):
                exec(_PHONE_CHECK_SCRIPT, {})
            self.assertEqual(connections.call_args_list[0].args, ("127.0.0.1", 8769))
            self.assertEqual(connections.call_args_list[1].args, ("127.0.0.1", 8773))
            self.assertEqual(proxy.request.call_args.args, ("GET", "/sms/capabilities"))
            proxy.getresponse.return_value.read.assert_not_called()
            android.getresponse.return_value.read.assert_not_called()
            self.assertEqual(
                proxy.request.call_args.kwargs["headers"]["Authorization"],
                "Bearer " + ("guided-client-" + "k" * 32 if guided else "synthetic-client"),
            )
            expected = "synthetic-override" if override and not guided else "synthetic-provisioned"
            self.assertEqual(
                android.request.call_args.kwargs["headers"]["Authorization"], "Bearer " + expected
            )
            proxy.close.assert_called_once()
            android.close.assert_called_once()
        self.assertNotIn("synthetic", output.getvalue())
        return json.loads(output.getvalue().removeprefix("ORC_SMS_STATUS_V1:"))

    def test_reports_hops_separately_without_exporting_credentials(self):
        self.assertEqual(
            self.run_remote(),
            {
                "proxy_http": 401,
                "android_http": 200,
                "android_credential_source": "provisioned file",
            },
        )

    def test_env_override_is_used_before_provisioned_file(self):
        self.assertEqual(
            self.run_remote(override=True)["android_credential_source"], "env override"
        )

    def test_report_validation_does_not_echo_untrusted_ssh_output(self):
        for output in [
            b"private-token",
            b'{"proxy_http":"private-token"}',
            b'ORC_SMS_STATUS_V1:{"proxy_http":true,"android_http":200,"android_credential_source":"missing"}',
        ]:
            with patch(
                "messagingforge.ssh_setup.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, output, b"private-error"),
            ):
                with self.assertRaises(SmsClientError) as result:
                    check_phone_sms("orc-phone")
                self.assertNotIn("private", str(result.exception))

    def test_cli_prints_only_validated_report(self):
        report = {
            "proxy_http": 200,
            "android_http": 401,
            "android_credential_source": "provisioned file",
        }
        output = StringIO()
        with (
            patch("sys.argv", ["messagingforge", "--check-phone-via-ssh", "orc-phone"]),
            patch("messagingforge.ssh_setup.check_phone_sms", return_value=report),
            patch("messagingforge_apps.__main__.OrcSmsClient") as client,
            redirect_stdout(output),
        ):
            self.assertEqual(main(), 1)
            client.assert_not_called()
        self.assertIn("phone config): 200", output.getvalue())
        self.assertIn("available to Termux): 401", output.getvalue())

    def test_login_banner_is_ignored_without_echoing_it(self):
        report = {
            "proxy_http": 401,
            "android_http": 200,
            "android_credential_source": "provisioned file",
        }
        encoded = b"private login banner\nORC_SMS_STATUS_V1:" + json.dumps(report).encode() + b"\n"
        with patch(
            "messagingforge.ssh_setup.subprocess.run",
            return_value=subprocess.CompletedProcess([], 0, encoded, b"private-stderr"),
        ):
            self.assertEqual(check_phone_sms("orc-phone"), report)

    def test_connection_and_remote_command_failures_are_distinct_and_sanitized(self):
        for code, expected in [
            (255, "SSH connection or key authentication failed"),
            (127, "Phone-side Python command failed"),
            (1, "Phone-side Python command failed"),
        ]:
            with (
                self.subTest(code=code),
                patch(
                    "messagingforge.ssh_setup.subprocess.run",
                    return_value=subprocess.CompletedProcess(
                        [], code, b"private-token", b"private-stderr"
                    ),
                ),
            ):
                with self.assertRaises(SmsClientError) as result:
                    check_phone_sms("orc-phone")
                self.assertIn(expected, str(result.exception))
                self.assertNotIn("private", str(result.exception))

    def test_duplicate_reports_are_rejected(self):
        report = b'ORC_SMS_STATUS_V1:{"proxy_http":200,"android_http":200,"android_credential_source":"missing"}\n'
        with patch(
            "messagingforge.ssh_setup.subprocess.run",
            return_value=subprocess.CompletedProcess([], 0, report + report, b""),
        ):
            with self.assertRaises(SmsClientError):
                check_phone_sms("orc-phone")

    def test_guided_connection_wins_over_stale_env_override(self):
        self.assertEqual(
            self.run_remote(override=True, guided=True)["android_credential_source"],
            "guided connection",
        )
