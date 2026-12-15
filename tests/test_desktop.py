"""Focused desktop formatting tests; skip when Tkinter is unavailable."""

import unittest

try:
    from messagingforge_apps.desktop import conversation_label, format_timestamp
except ImportError:
    conversation_label = None
    format_timestamp = None


@unittest.skipIf(conversation_label is None, "Tkinter is not installed")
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
