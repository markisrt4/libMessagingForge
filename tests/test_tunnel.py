"""Synthetic loopback HTTP and mocked SSH tests; no phone or real SMS access."""

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from messagingforge.orc_sms import OrcSmsClient, SmsClientError, token_from_service_manager_env
from messagingforge.ssh_setup import _REMOTE_SCRIPT, import_sms_token


@contextmanager
def endpoint(redirect=False):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.path, self.headers.get("Authorization")))
            self.send_response(302 if redirect else 200)
            if redirect:
                self.send_header("Location", "/redirected")
            self.end_headers()
            if not redirect:
                self.wfile.write(
                    b'{"read_sms_granted":true,"send_sms_granted":false,"send_supported":false}'
                )

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port, calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class TunnelTransportTests(unittest.TestCase):
    def test_custom_loopback_port_and_auth_bypass_proxies(self):
        with endpoint() as (port, calls), patch("urllib.request.getproxies") as proxies:
            flags = OrcSmsClient("synthetic-token", f"http://127.0.0.1:{port}").capabilities()
            self.assertTrue(flags["read_sms_granted"])
            self.assertEqual(calls, [("/sms/capabilities", "Bearer synthetic-token")])
            proxies.assert_not_called()

    def test_redirect_cannot_forward_credential(self):
        with endpoint(redirect=True) as (port, calls):
            with self.assertRaisesRegex(SmsClientError, "HTTP 302"):
                OrcSmsClient("synthetic-token", f"http://127.0.0.1:{port}").capabilities()
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0], "/sms/capabilities")

    def test_rejects_remote_and_malformed_endpoints(self):
        for url in [
            "http://localhost:8769",
            "http://127.0.0.2:8769",
            "https://127.0.0.1:8769",
            "http://127.0.0.1:0",
            "http://127.0.0.1:65536",
            "http://127.0.0.1:8769/path",
            "http://user@127.0.0.1:8769",
            "http://127.0.0.1:8769?x=1",
            "http://example.org:8769",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                OrcSmsClient("synthetic-token", url)


class SshImportTests(unittest.TestCase):
    def test_dangling_symlink_cannot_be_used_as_destination(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("messagingforge.ssh_setup.subprocess.run") as ssh,
        ):
            path = Path(directory) / "sms.env"
            path.symlink_to(Path(directory) / "missing")
            with self.assertRaisesRegex(SmsClientError, "already exists"):
                import_sms_token("orc-phone", path)
            ssh.assert_not_called()

    def test_import_only_sms_token_with_private_permissions(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch(
                "messagingforge.ssh_setup.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, b"synthetic-sms-token", b""),
            ) as ssh,
        ):
            path = Path(directory) / "private" / "sms.env"
            import_sms_token("orc-phone", path)
            self.assertEqual(token_from_service_manager_env(path), "synthetic-sms-token")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            command = ssh.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", command)
            self.assertIn("BatchMode=yes", command)
            self.assertNotIn("synthetic-sms-token", " ".join(command))
            with self.assertRaisesRegex(SmsClientError, "already exists"):
                import_sms_token("orc-phone", path)
            self.assertEqual(ssh.call_count, 1)

    def test_ssh_failure_or_banner_is_sanitized_without_file(self):
        for result in [
            subprocess.CompletedProcess([], 1, b"private-token", b"private-detail"),
            subprocess.CompletedProcess([], 0, b"Welcome\nprivate-token", b""),
        ]:
            with (
                tempfile.TemporaryDirectory() as directory,
                patch("messagingforge.ssh_setup.subprocess.run", return_value=result),
            ):
                path = Path(directory) / "sms.env"
                with self.assertRaises(SmsClientError) as error:
                    import_sms_token("orc-phone", path)
                self.assertFalse(path.exists())
                self.assertNotIn("private-token", str(error.exception))
                self.assertNotIn("private-detail", str(error.exception))

    def test_alias_cannot_inject_ssh_options_or_shell(self):
        with patch("messagingforge.ssh_setup.subprocess.run") as ssh:
            for alias in ["-oProxyCommand=command", "host;command", "user@host", "host name"]:
                with self.assertRaises(SmsClientError):
                    import_sms_token(alias, Path("/unused/sms.env"))
            ssh.assert_not_called()

    def test_remote_extraction_excludes_admin_and_provisioning_tokens(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".config/openroadcode/service-manager/env"
            path.parent.mkdir(parents=True)
            path.write_text(
                "OPENROADCODE_SERVICE_MANAGER_TOKEN=admin-secret\n"
                'export OPENROADCODE_SMS_TOKEN="synthetic-sms-token"\n'
                "OPENROADCODE_SMS_PROVISION_TOKEN=provision-secret\n"
            )
            path.chmod(0o600)
            env = dict(os.environ, HOME=directory)
            result = subprocess.run(
                [sys.executable, "-c", _REMOTE_SCRIPT], capture_output=True, env=env
            )
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"synthetic-sms-token")
            self.assertEqual(result.stderr, b"")
            path.chmod(0o644)
            denied = subprocess.run(
                [sys.executable, "-c", _REMOTE_SCRIPT], capture_output=True, env=env
            )
            self.assertNotEqual(denied.returncode, 0)
            self.assertEqual(denied.stdout, b"")
            self.assertEqual(denied.stderr, b"")

    def test_remote_import_prefers_guided_credential_without_legacy_env(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "openroadcode/service-manager/sms-client-token"
            path.parent.mkdir(parents=True)
            expected = b"guided-client-" + b"k" * 32
            path.write_bytes(expected)
            path.chmod(0o600)
            env = dict(os.environ, HOME=directory, XDG_CONFIG_HOME=directory)
            result = subprocess.run(
                [sys.executable, "-c", _REMOTE_SCRIPT], capture_output=True, env=env
            )
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, expected)
            self.assertEqual(result.stderr, b"")
