"""! @brief KDE-friendly SMS viewer with confirmed, user-initiated sending.

Uses Tkinter from the system Python. Network calls run off the UI thread.
No SMS content or credentials are logged.
"""

from __future__ import annotations

import argparse
import queue
import re
import threading
import tkinter as tk
import uuid
from tkinter import messagebox, ttk
from typing import Any, Callable

from messagingforge.orc_sms import (
    OrcSmsClient,
    SmsClientError,
    token_from_service_manager_env,
)

from .layout import build_layout
from .options import add_connection_arguments
from .picker import RecipientPicker
from .presentation import conversation_label as conversation_label
from .presentation import format_timestamp as format_timestamp
from .theme import MUTED


class MessagingWindow:
    """! @brief Manage conversations, drafts and confirmed sends on the Tk thread."""

    status: tk.Label
    refresh_button: tk.Button
    tree: ttk.Treeview
    thread_title: tk.Label
    messages: tk.Text
    draft_recipient: tk.Label
    draft_text: tk.Text
    draft_count: tk.Label
    copy_button: tk.Button
    send_button: tk.Button

    def __init__(self, root: tk.Tk, client: OrcSmsClient) -> None:
        """! @brief Initialize the instance with its dependencies.
        @param self Current instance.
        @param root Tk application window.
        @param client Authenticated SMS bridge client.
        """
        self.root = root
        self.client = client
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.conversations: list[dict[str, Any]] = []
        self.contact_names: dict[str, str] = {}
        self.active_thread: int | None = None
        self.request_id = 0
        self.drafts: dict[str, str] = {}
        self.active_address = ""
        self.send_in_progress = False
        self.last_send_id: str | None = None
        self.recipient_picker: RecipientPicker | None = None

        build_layout(self)
        root.after(100, self.poll)
        self.refresh()

    def dispatch(self, kind: str, operation: Callable[..., Any], *args: Any) -> None:
        """! @brief Run a bridge operation off the UI thread and queue its result.
        @param self Current instance.
        @param kind Queue event name.
        @param operation Callable to execute in a worker.
        @param args Positional arguments for the operation.
        """

        def worker() -> None:
            try:
                value = operation(*args)
                self.events.put((kind, value))
            except (SmsClientError, ValueError) as exc:
                self.events.put((kind + "_error", str(exc)))
            except Exception:
                self.events.put((kind + "_error", "Unexpected SMS client error"))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def number_key(value: str) -> str:
        """! @brief Normalize a North American number for contact lookup.
        @param value Input to validate or normalize.
        @return Digits used for lookup.
        """
        digits = re.sub(r"[^0-9]", "", value)
        return digits[-10:] if len(digits) == 11 and digits.startswith("1") else digits

    def display_address(self, address: str) -> str:
        """! @brief Resolve a contact name with a number fallback.
        @param self Current instance.
        @param address Destination phone number.
        @return Contact label or number.
        """
        name = self.contact_names.get(self.number_key(address), "")
        return f"{name} ({address})" if name else address

    def redraw_conversations(self) -> None:
        """! @brief Rebuild the conversation list using current contact names.
        @param self Current instance.
        """
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.conversations):
            address = conversation_label(item)
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                text=f"  {self.display_address(address)}\n  {format_timestamp(item.get('date'))}",
            )
        if selected and int(selected[0]) < len(self.conversations):
            self.tree.selection_set(selected[0])
        if self.active_address:
            self.thread_title.configure(text=self.display_address(self.active_address))

    def refresh(self) -> None:
        """! @brief Request updated conversations and contact names.
        @param self Current instance.
        """
        self.status.configure(text="Loading conversations…", fg=MUTED)
        self.refresh_button.configure(state="disabled")
        self.dispatch("conversations", self.client.conversations, 200)
        self.dispatch("contacts_refresh", self.client.contacts, 200)

    def open_selected(self, _event: object = None) -> None:
        """! @brief Request history for the selected thread.
        @param self Current instance.
        @param _event Optional Tk event.
        """
        selected = self.tree.selection()
        if not selected:
            return
        index = int(selected[0])
        item = self.conversations[index]
        try:
            thread_id = int(item["thread_id"])
            if thread_id <= 0:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            self.status.configure(text="Invalid conversation ID", fg="#fca5a5")
            return
        self.active_thread = thread_id
        self.active_address = conversation_label(item)
        self.load_draft()
        self.request_id += 1
        request_id = self.request_id
        self.thread_title.configure(text=self.display_address(self.active_address))
        self.show_messages([])
        self.status.configure(text="Loading messages…", fg=MUTED)
        self.dispatch("messages", lambda: (request_id, self.client.messages(thread_id, 200)))

    def draft_key(self) -> str:
        """! @brief Identify the active draft.
        @param self Current instance.
        @return Key for the in-memory draft.
        """
        return (
            f"thread:{self.active_thread}"
            if self.active_thread is not None
            else f"to:{self.active_address}"
        )

    def new_message(self) -> None:
        """! @brief Open the recipient picker and request contacts asynchronously.
        @param self Current instance.
        """
        if self.recipient_picker is not None:
            self.recipient_picker.lift()
            return
        addresses = [str(item.get("address") or "") for item in self.conversations]
        picker = RecipientPicker(
            self.root,
            addresses,
            self.compose_recipient,
            lambda: setattr(self, "recipient_picker", None),
        )
        self.recipient_picker = picker

        def load_contacts() -> tuple[RecipientPicker, list[dict[str, Any]] | None]:
            try:
                result = self.client.contacts(200)
            except Exception:
                result = None
            return picker, result

        self.dispatch("picker_contacts", load_contacts)

    def compose_recipient(self, address: str) -> None:
        # Selecting a recipient only opens a draft. Sending retains confirmation.
        """! @brief Start composing for the chosen address.
        @param self Current instance.
        @param address Destination phone number.
        """
        for index, item in enumerate(self.conversations):
            if str(item.get("address") or "") == address:
                self.tree.selection_set(str(index))
                self.tree.see(str(index))
                self.open_selected()
                return
        self.tree.selection_remove(self.tree.selection())
        self.active_thread = None
        self.active_address = address
        self.request_id += 1
        self.thread_title.configure(text=f"New message to {self.display_address(address)}")
        self.show_messages([])
        self.load_draft()
        self.draft_text.focus_set()
        self.status.configure(text="New SMS draft (not sent)", fg=MUTED)

    def update_draft(self, _event: object = None) -> None:
        """! @brief Save edits in memory for this recipient.
        @param self Current instance.
        @param _event Optional Tk event.
        """
        if not self.active_address:
            return
        value = self.draft_text.get("1.0", "end-1c")
        self.drafts[self.draft_key()] = value
        self.draft_count.configure(text=f"{len(value)} characters")
        self.copy_button.configure(state="normal" if value else "disabled")
        self.send_button.configure(
            state="normal" if value.strip() and not self.send_in_progress else "disabled"
        )

    def confirm_send(self) -> None:
        """! @brief Ask for confirmation before submitting a draft.
        @param self Current instance.
        """
        if self.send_in_progress or not self.active_address:
            return
        address = self.active_address
        body = self.draft_text.get("1.0", "end-1c")
        if not body.strip() or not address or address == "Unknown contact":
            return
        if len(body) > 4096:
            messagebox.showerror("SMS too long", "SMS body must be at most 4096 characters.")
            return
        # Snapshot recipient and message before confirmation, never use a later selection.
        confirmed = messagebox.askyesno(
            "Confirm SMS transmission",
            f"Send an SMS to:\n{address}\n\n"
            f"Message length: {len(body)} characters\n\n"
            "This will transmit a real SMS through your phone. Continue?",
            parent=self.root,
        )
        if not confirmed:
            return
        request_id = uuid.uuid4().hex
        self.last_send_id = request_id
        self.send_in_progress = True
        self.send_button.configure(state="disabled")
        self.status.configure(text="Submitting SMS…", fg=MUTED)
        self.dispatch("send", self.client.send, address, body, request_id)

    def check_send_status(self) -> None:
        """! @brief Request the status of the pending submission.
        @param self Current instance.
        """
        if self.last_send_id is not None:
            self.dispatch("send_status", self.client.send_status, self.last_send_id)

    def copy_draft(self) -> None:
        """! @brief Copy draft text to the system clipboard.
        @param self Current instance.
        """
        if not self.active_address:
            return
        value = self.drafts.get(self.draft_key(), "")
        if value:
            self.root.clipboard_clear()
            self.root.clipboard_append(value)
            self.status.configure(text="Draft copied (not sent)", fg=MUTED)

    def load_draft(self) -> None:
        """! @brief Restore the active draft into the editor.
        @param self Current instance.
        """
        self.draft_text.configure(state="normal")
        self.draft_text.delete("1.0", "end")
        if self.active_address:
            self.draft_text.insert("1.0", self.drafts.get(self.draft_key(), ""))
            self.draft_recipient.configure(text=f"Draft for {self.active_address}")
        else:
            self.draft_recipient.configure(text="Select a conversation to compose a draft")
            self.draft_text.configure(state="disabled")
        self.update_draft()

    def show_messages(self, items: list[dict[str, Any]]) -> None:
        """! @brief Render the selected thread in the history pane.
        @param self Current instance.
        @param items Message records for the selected thread.
        """
        self.messages.configure(state="normal")
        self.messages.delete("1.0", "end")
        for item in reversed(items):
            direction = "Sent" if item.get("type") == 2 else "Received"
            stamp = format_timestamp(item.get("date"))
            self.messages.insert("end", f"{direction}  ·  {stamp}\n", "meta")
            self.messages.insert("end", str(item.get("body") or "") + "\n\n", "body")
        if not items:
            self.messages.insert("end", "No messages to display.")
        self.messages.configure(state="disabled")
        self.messages.see("end")

    def poll(self) -> None:
        """! @brief Apply queued worker results and schedule the next UI update.
        @param self Current instance.
        """
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "picker_contacts":
                    picker, contacts = value
                    # A closed/replaced picker must never receive a late result.
                    if self.recipient_picker is not None and picker is self.recipient_picker:
                        if contacts is None:
                            picker.contacts_unavailable()
                        else:
                            picker.set_contacts(contacts)
                elif kind == "contacts_refresh":
                    self.contact_names = {
                        self.number_key(str(item.get("number") or "")): str(
                            item.get("name") or ""
                        ).strip()
                        for item in value
                        if item.get("number") and str(item.get("name") or "").strip()
                    }
                    self.redraw_conversations()
                elif kind == "contacts_refresh_error":
                    pass
                elif kind == "conversations":
                    self.conversations = value
                    self.redraw_conversations()
                    self.status.configure(
                        text=f"Connected · {len(value)} conversations", fg="#86efac"
                    )
                    self.refresh_button.configure(state="normal")
                elif kind == "conversations_error":
                    self.status.configure(text=str(value), fg="#fca5a5")
                    self.refresh_button.configure(state="normal")
                elif kind == "messages":
                    request_id, messages = value
                    if request_id == self.request_id:
                        self.show_messages(messages)
                        self.status.configure(
                            text=f"Connected · {len(messages)} messages", fg="#86efac"
                        )
                elif kind == "send":
                    self.send_in_progress = False
                    self.status.configure(
                        text="SMS submitted; transmission not yet confirmed", fg=MUTED
                    )
                    self.update_draft()
                    self.root.after(1500, self.check_send_status)
                elif kind == "send_error":
                    self.send_in_progress = False
                    self.status.configure(
                        text="SMS result uncertain; do not retry automatically", fg="#fca5a5"
                    )
                    self.update_draft()
                    messagebox.showwarning(
                        "SMS send result",
                        "The request did not complete successfully. It may still have "
                        "been transmitted. Check its status before attempting another send.",
                        parent=self.root,
                    )
                elif kind == "send_status":
                    state = str(value.get("status", "unknown"))
                    self.status.configure(
                        text=f"SMS transmission status: {state} (not delivery confirmation)",
                        fg="#86efac" if state == "sent" else MUTED,
                    )
                elif kind == "send_status_error":
                    self.status.configure(
                        text="SMS status unavailable; do not resend automatically", fg="#fca5a5"
                    )
                elif kind == "messages_error":
                    self.status.configure(text=str(value), fg="#fca5a5")
        except queue.Empty:
            pass
        self.root.after(100, self.poll)


def main() -> int:
    """! @brief Run the client and report its exit status.
    @return Process exit code.
    """
    parser = argparse.ArgumentParser(description="MessagingForge SMS desktop client")
    add_connection_arguments(parser)
    args = parser.parse_args()
    try:
        client = OrcSmsClient(
            token_from_service_manager_env(args.config), f"http://127.0.0.1:{args.port}"
        )
    except (SmsClientError, ValueError) as exc:
        print(f"Unable to start libMessagingForge: {exc}")
        return 1
    try:
        root = tk.Tk()
    except tk.TclError:
        print("Unable to open desktop display. Set DISPLAY and install python3-tk.")
        return 1
    MessagingWindow(root, client)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        # Ctrl+C from the launching terminal is an intentional shutdown.
        print("\nlibMessagingForge closed.")
    finally:
        try:
            root.destroy()
        except tk.TclError:
            # The window may already have been destroyed by its close button.
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
