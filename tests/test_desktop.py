"""Focused desktop formatting tests; no display or live SMS required."""
import unittest

from techforge_messaging.desktop import conversation_label, format_timestamp


class DesktopFormattingTests(unittest.TestCase):
    def test_conversation_label(self):
        self.assertEqual(conversation_label({"address": "+15551234567"}), "+15551234567")

    def test_unknown_contact(self):
        self.assertEqual(conversation_label({}), "Unknown contact")

    def test_invalid_timestamp(self):
        self.assertEqual(format_timestamp(None), "")
        self.assertEqual(format_timestamp("invalid"), "")


if __name__ == "__main__":
    unittest.main()
