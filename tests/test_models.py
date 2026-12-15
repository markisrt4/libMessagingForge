import unittest

from messagingforge.models import DeliveryState, Message, MessageDirection


class MessageTests(unittest.TestCase):
    def test_inbound_message(self):
        msg = Message(
            "m1",
            "personal",
            "+15551234567",
            "hello",
            MessageDirection.INBOUND,
            DeliveryState.RECEIVED,
            1,
        )
        self.assertEqual(msg.account_id, "personal")

    def test_missing_account_rejected(self):
        with self.assertRaises(ValueError):
            Message(
                "m1",
                "",
                "+15551234567",
                "hello",
                MessageDirection.OUTBOUND,
                DeliveryState.QUEUED,
                1,
            )

    def test_negative_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            Message(
                "m1",
                "personal",
                "+15551234567",
                "hello",
                MessageDirection.OUTBOUND,
                DeliveryState.QUEUED,
                -1,
            )


if __name__ == "__main__":
    unittest.main()
