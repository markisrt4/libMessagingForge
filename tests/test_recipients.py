"""Synthetic recipients only; no device or SMS transport access."""

import unittest

from messagingforge.recipients import recipient_choices, search_recipients, valid_recipient


class RecipientTests(unittest.TestCase):
    def setUp(self):
        self.choices = recipient_choices(
            [
                {"name": "Alex", "number": "+1 (202) 555-0101"},
                {"name": "Alex", "number": "+1 (202) 555-0102"},
                {"name": "Alex", "number": "+1 (202) 555-0101"},
                {"name": "Zoë", "number": "5550103"},
                {"name": "", "number": "12345"},
                {"name": "No number"},
            ],
            ["+12025550101", "5550104", "not a number"],
        )

    def test_duplicate_names_and_multiple_numbers_remain_distinct(self):
        rows = search_recipients(self.choices, "aLeX")
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0].number, rows[1].number)
        self.assertEqual(len(self.choices), 5)

    def test_search_formatted_numbers_and_unicode_names(self):
        self.assertEqual(len(search_recipients(self.choices, "202555")), 2)
        self.assertEqual(len(search_recipients(self.choices, "(202) 555-0102")), 1)
        self.assertEqual(len(search_recipients(self.choices, "ZOË")), 1)
        self.assertEqual(len(search_recipients(self.choices, "missing")), 0)
        self.assertEqual(search_recipients(self.choices, "  "), self.choices)

    def test_manual_numbers_and_short_codes(self):
        for number in ["123", "+44 20 7946 0018", "202.555.0100"]:
            self.assertTrue(valid_recipient(number))
        for number in ["", "Alex", "12", "+1234567890123456", "123;456", "++123", "1e23"]:
            self.assertFalse(valid_recipient(number))

    def test_personal_data_not_in_repr(self):
        self.assertNotIn("555", repr(self.choices))
        self.assertNotIn("Alex", repr(self.choices))
