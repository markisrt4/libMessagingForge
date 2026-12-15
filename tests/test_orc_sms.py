import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from messagingforge.orc_sms import OrcSmsClient, SmsClientError, token_from_service_manager_env


class FakeResponse:
    status = 200

    def __init__(self, data):
        self.data = json.dumps(data).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size):
        return self.data[:size]


class SmsClientTests(unittest.TestCase):
    def test_reads_private_token(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "env"
            path.write_text("export OPENROADCODE_SMS_TOKEN='abc_123-XYZ'\n")
            path.chmod(0o600)
            self.assertEqual(token_from_service_manager_env(path), "abc_123-XYZ")

    def test_rejects_public_token_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "env"
            path.write_text("OPENROADCODE_SMS_TOKEN=secret\n")
            path.chmod(0o644)
            with self.assertRaises(SmsClientError):
                token_from_service_manager_env(path)

    def test_conversations_authenticated(self):
        with patch(
            "messagingforge.orc_sms.urlopen",
            return_value=FakeResponse({"conversations": [{"thread_id": 1, "address": "private"}]}),
        ) as opener:
            rows = OrcSmsClient("secret").conversations(limit=3)
            self.assertEqual(rows[0]["thread_id"], 1)
            request = opener.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer secret")
            self.assertIn("limit=3", request.full_url)

    def test_messages_include_thread_id(self):
        with patch(
            "messagingforge.orc_sms.urlopen", return_value=FakeResponse({"messages": [{"id": 2}]})
        ) as opener:
            self.assertEqual(len(OrcSmsClient("secret").messages(42)), 1)
            self.assertIn("thread_id=42", opener.call_args.args[0].full_url)

    def test_rejects_invalid_thread(self):
        with self.assertRaises(ValueError):
            OrcSmsClient("secret").messages(0)

    def test_rejects_remote_endpoint(self):
        with self.assertRaises(ValueError):
            OrcSmsClient("secret", "http://example.org:8769")

    def test_rejects_invalid_response_without_leaking_body(self):
        with patch(
            "messagingforge.orc_sms.urlopen",
            return_value=FakeResponse({"messages": [{"body": "private text"}]}),
        ):
            with self.assertRaises(SmsClientError) as result:
                OrcSmsClient("secret").conversations()
            self.assertNotIn("private text", str(result.exception))


if __name__ == "__main__":
    unittest.main()
