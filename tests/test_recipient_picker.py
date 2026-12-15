"""Tk behavior tests with fake contacts; require an X11 display, never send SMS."""

import queue
import tkinter as tk
import unittest
from unittest.mock import Mock

from messagingforge_apps.desktop import MessagingWindow, RecipientPicker


class RecipientPickerTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("X11 display unavailable")
        self.root.geometry("600x350")
        self.root.update()
        self.chosen = Mock()
        self.closed = Mock()
        self.picker = RecipientPicker(self.root, ["12345"], self.chosen, self.closed)
        self.root.update()

    def tearDown(self):
        if hasattr(self, "root"):
            for timer in self.root.tk.call("after", "info"):
                self.root.after_cancel(timer)
            self.root.destroy()

    def test_compact_layout_and_explicit_selection(self):
        picker = self.picker
        picker.set_contacts(
            [{"name": "Alex", "number": "2025550101"}, {"name": "Alex", "number": "2025550102"}]
        )
        self.root.update()
        self.assertLessEqual(picker.winfo_width(), 600)
        self.assertLessEqual(picker.winfo_height(), 350)
        self.assertGreater(picker.results.winfo_height(), 48)
        for button in [picker.use_selected, picker.use_typed]:
            self.assertLessEqual(
                button.winfo_rooty() + button.winfo_height(),
                picker.winfo_rooty() + picker.winfo_height(),
            )
        picker.query.set("alex")
        self.assertEqual(len(picker.visible_choices), 2)
        picker.choose_typed()  # A name is never silently resolved to one number.
        self.chosen.assert_not_called()
        picker.results.selection_set("1")
        picker.choose_selected()
        self.chosen.assert_called_once_with("2025550102")
        self.closed.assert_called_once()

    def test_query_survives_contacts_and_typing_clears_selection(self):
        picker = self.picker
        picker.query.set("alex")
        picker.set_contacts([{"name": "Alex", "number": "2025550101"}])
        self.assertEqual(picker.query.get(), "alex")
        picker.results.selection_set("0")
        picker.query.set("12345")
        self.assertEqual(picker.results.selection(), ())
        picker.choose_typed()
        self.chosen.assert_called_once_with("12345")

    def test_empty_failed_and_late_contacts(self):
        picker = self.picker
        picker.set_contacts([])
        picker.contacts_unavailable()
        picker.query.set("99999")
        picker.close()
        picker.set_contacts([{"name": "Late", "number": "2025550101"}])
        picker.choose_typed()
        self.chosen.assert_not_called()
        self.closed.assert_called_once()

    def test_old_completion_cannot_change_reopened_picker(self):
        old = self.picker
        old.close()
        window = MessagingWindow.__new__(MessagingWindow)
        window.root = self.root
        window.events = queue.Queue()
        window.recipient_picker = Mock()
        window.events.put(("picker_contacts", (old, [{"name": "Late", "number": "12345"}])))
        window.poll()
        window.recipient_picker.set_contacts.assert_not_called()
        window.recipient_picker.contacts_unavailable.assert_not_called()
        window.events.put(("picker_contacts", (window.recipient_picker, None)))
        window.poll()
        window.recipient_picker.contacts_unavailable.assert_called_once()
