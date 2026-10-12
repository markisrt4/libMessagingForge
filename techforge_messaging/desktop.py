"""KDE-friendly SMS viewer with confirmed, user-initiated sending.

Uses Tkinter from the system Python. Network calls run off the UI thread.
No SMS content or credentials are logged.
"""
from __future__ import annotations

from datetime import datetime
import queue
import re
import uuid
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from .orc_sms import OrcSmsClient, SmsClientError, token_from_service_manager_env

BG = "#141b25"
PANEL = "#1c2735"
CARD = "#263446"
TEXT = "#edf3fa"
MUTED = "#a9b8c9"
ACCENT = "#60a5fa"
BORDER = "#35475c"


def format_timestamp(milliseconds: object) -> str:
    """Render Android epoch milliseconds without failing on malformed data."""
    try:
        return datetime.fromtimestamp(int(milliseconds) / 1000).strftime("%b %d, %H:%M")
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


def conversation_label(item: dict) -> str:
    """Conversation label without leaking data to logs."""
    return str(item.get("address") or "Unknown contact")


class MessagingWindow:
    def __init__(self, root: tk.Tk, client: OrcSmsClient):
        self.root = root
        self.client = client
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.conversations: list[dict] = []
        self.contact_names: dict[str, str] = {}
        self.active_thread: int | None = None
        self.request_id = 0
        self.drafts: dict[str, str] = {}
        self.active_address = ""
        self.send_in_progress = False
        self.last_send_id: str | None = None

        root.title("TechForge Messaging")
        root.geometry("980x560")
        root.minsize(600, 350)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TF.Treeview", background=PANEL, foreground=TEXT,
                        fieldbackground=PANEL, borderwidth=0, rowheight=56,
                        font=("Sans", 11))
        style.map("TF.Treeview", background=[("selected", CARD)],
                  foreground=[("selected", TEXT)])
        style.configure("TF.Vertical.TScrollbar", background=CARD,
                        troughcolor=PANEL, arrowcolor=TEXT)

        header = tk.Frame(root, bg=BG, padx=22, pady=16)
        header.pack(fill="x")
        tk.Label(header, text="TechForge Messaging", bg=BG, fg=TEXT,
                 font=("Sans", 19, "bold")).pack(side="left")
        self.status = tk.Label(header, text="Connecting…", bg=BG, fg=MUTED,
                               font=("Sans", 10))
        self.status.pack(side="right", padx=(14, 0))
        self.refresh_button = tk.Button(header, text="Refresh", command=self.refresh,
                                        bg=CARD, fg=TEXT, activebackground=BORDER,
                                        activeforeground=TEXT, relief="flat",
                                        padx=14, pady=7)
        self.refresh_button.pack(side="right")

        body = tk.PanedWindow(root, orient="horizontal", bg=BG, sashwidth=6,
                              sashrelief="flat", borderwidth=0)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        left = tk.Frame(body, bg=PANEL)
        body.add(left, minsize=180, width=270)
        tk.Label(left, text="Conversations", bg=PANEL, fg=TEXT,
                 font=("Sans", 14, "bold"), anchor="w", padx=16,
                 pady=14).pack(fill="x")
        tk.Button(left, text="+ New Message", command=self.new_message,
                  bg=ACCENT, fg=BG, activebackground=BORDER,
                  relief="flat", padx=12, pady=7).pack(
                      side="top", fill="x", padx=10, pady=(0, 8))
        self.tree = ttk.Treeview(left, columns=("when",), show="tree",
                                 selectmode="browse", style="TF.Treeview")
        scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.open_selected)

        right = tk.Frame(body, bg=PANEL)
        body.add(right, minsize=320)
        self.thread_title = tk.Label(right, text="Select a conversation",
                                     bg=PANEL, fg=TEXT, font=("Sans", 14, "bold"),
                                     anchor="w", padx=18, pady=14)
        self.thread_title.pack(fill="x")
        self.messages = tk.Text(right, bg=PANEL, fg=TEXT, insertbackground=TEXT,
                                relief="flat", borderwidth=0, wrap="word",
                                padx=20, pady=16, font=("Sans", 11),
                                state="disabled", spacing3=12)
        self.messages.tag_configure("meta", foreground=ACCENT, font=("Sans", 9, "bold"))
        self.messages.tag_configure("body", foreground=TEXT)
        msg_scroll = ttk.Scrollbar(right, orient="vertical", command=self.messages.yview)
        self.messages.configure(yscrollcommand=msg_scroll.set)
        msg_scroll.pack(side="right", fill="y")
        # Reserve composer space first so Text cannot push it below the window.
        composer = tk.Frame(right, bg=CARD, padx=10, pady=6)
        composer.pack(side="bottom", fill="x")
        self.draft_recipient = tk.Label(
            composer, text="Select a conversation to compose a draft",
            bg=CARD, fg=MUTED, anchor="w", font=("Sans", 10))
        self.draft_recipient.pack(fill="x", pady=(0, 6))
        self.draft_text = tk.Text(
            composer, height=2, wrap="word", bg=PANEL, fg=TEXT,
            insertbackground=TEXT, relief="flat", padx=10, pady=8,
            font=("Sans", 11), state="disabled")
        self.draft_text.pack(fill="x")
        self.draft_text.bind("<KeyRelease>", self.update_draft)
        controls = tk.Frame(composer, bg=CARD)
        controls.pack(fill="x", pady=(6, 0))
        self.draft_count = tk.Label(controls, text="0 characters",
                                    bg=CARD, fg=MUTED)
        self.draft_count.pack(side="left")
        self.copy_button = tk.Button(
            controls, text="Copy draft", command=self.copy_draft,
            state="disabled", bg=PANEL, fg=TEXT, relief="flat",
            padx=12, pady=5)
        self.copy_button.pack(side="right")
        self.send_button = tk.Button(
            controls, text="Send SMS", command=self.confirm_send,
            state="disabled", bg=ACCENT, fg=BG, relief="flat",
            padx=12, pady=5)
        self.send_button.pack(side="right", padx=(8, 0))
        self.messages.pack(side="top", fill="both", expand=True)
        tk.Label(composer, text="SMS sends require explicit confirmation",
                 bg=CARD, fg=MUTED, anchor="w",
                 font=("Sans", 9)).pack(fill="x", pady=(5, 0))

        root.after(100, self.poll)
        self.refresh()

    def dispatch(self, kind: str, operation, *args):
        def worker():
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
        digits = re.sub(r"[^0-9]", "", value)
        return digits[-10:] if len(digits) == 11 and digits.startswith("1") else digits

    def display_address(self, address: str) -> str:
        name = self.contact_names.get(self.number_key(address), "")
        return f"{name} ({address})" if name else address

    def redraw_conversations(self):
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.conversations):
            address = conversation_label(item)
            self.tree.insert("", "end", iid=str(index),
                             text=f"  {self.display_address(address)}\n  {format_timestamp(item.get('date'))}")
        if selected and int(selected[0]) < len(self.conversations):
            self.tree.selection_set(selected[0])
        if self.active_address:
            self.thread_title.configure(text=self.display_address(self.active_address))

    def refresh(self):
        self.status.configure(text="Loading conversations…", fg=MUTED)
        self.refresh_button.configure(state="disabled")
        self.dispatch("conversations", self.client.conversations, 200)
        self.dispatch("contacts_refresh", self.client.contacts, 200)

    def open_selected(self, _event=None):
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
        return f"thread:{self.active_thread}" if self.active_thread is not None else f"to:{self.active_address}"

    def new_message(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("New SMS")
        dialog.configure(bg=PANEL)
        dialog.geometry("440x300")
        dialog.transient(self.root)
        dialog.grab_set()
        tk.Label(dialog, text="Recipient number or Android contact",
                 bg=PANEL, fg=TEXT, padx=14, pady=12).pack(fill="x")
        known = list(dict.fromkeys(
            str(item.get("address") or "") for item in self.conversations
            if item.get("address")))
        choices = {self.display_address(number): number for number in known}
        recipient = ttk.Combobox(dialog, values=sorted(choices), font=("Sans", 12))
        recipient.pack(fill="x", padx=14)
        recipient.focus_set()
        lookup_status = tk.StringVar(value="Loading phone contacts…")
        def load_contacts():
            try:
                contacts = self.client.contacts(200)
                self.events.put(("contact_choices", (dialog, recipient, choices, lookup_status, contacts)))
            except (SmsClientError, ValueError):
                self.events.put(("contact_choices_error", (dialog, lookup_status)))
        threading.Thread(target=load_contacts, daemon=True).start()
        tk.Label(dialog, textvariable=lookup_status, bg=PANEL, fg=MUTED).pack(fill="x")
        tk.Label(dialog, text="Type a number or choose from the dropdown.",
                 bg=PANEL, fg=MUTED, padx=14, pady=8).pack(fill="x")
        def choose():
            selected = recipient.get().strip()
            address = choices.get(selected, selected)
            # SMS numbers may be short codes or international numbers.
            digits = re.sub(r"[^0-9]", "", address)
            if not re.fullmatch(r"\+?[0-9 ()-]{3,24}", address) or not 3 <= len(digits) <= 15:
                messagebox.showerror("Invalid recipient", "Enter a valid phone number or SMS short code.", parent=dialog)
                return
            dialog.destroy()
            # Existing thread selection is preferable when an exact address matches.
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
            self.thread_title.configure(text=f"New message to {address}")
            self.show_messages([])
            self.load_draft()
            self.draft_text.focus_set()
            self.status.configure(text="New SMS draft (not sent)", fg=MUTED)
        tk.Button(dialog, text="Compose", command=choose,
                  bg=ACCENT, fg=BG, padx=12, pady=6).pack(pady=8)
        recipient.bind("<Return>", lambda _event: choose())

    def update_draft(self, _event=None):
        if not self.active_address:
            return
        value = self.draft_text.get("1.0", "end-1c")
        self.drafts[self.draft_key()] = value
        self.draft_count.configure(text=f"{len(value)} characters")
        self.copy_button.configure(state="normal" if value else "disabled")
        self.send_button.configure(state="normal" if value.strip() and not self.send_in_progress else "disabled")

    def confirm_send(self):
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

    def check_send_status(self):
        if self.last_send_id is not None:
            self.dispatch("send_status", self.client.send_status, self.last_send_id)

    def copy_draft(self):
        if not self.active_address:
            return
        value = self.drafts.get(self.draft_key(), "")
        if value:
            self.root.clipboard_clear()
            self.root.clipboard_append(value)
            self.status.configure(text="Draft copied (not sent)", fg=MUTED)

    def load_draft(self):
        self.draft_text.configure(state="normal")
        self.draft_text.delete("1.0", "end")
        if self.active_address:
            self.draft_text.insert("1.0", self.drafts.get(self.draft_key(), ""))
            self.draft_recipient.configure(text=f"Draft for {self.active_address}")
        else:
            self.draft_recipient.configure(text="Select a conversation to compose a draft")
            self.draft_text.configure(state="disabled")
        self.update_draft()

    def show_messages(self, items: list[dict]):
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

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "contact_choices":
                    dialog, recipient, choices, lookup_status, contacts = value
                    if dialog.winfo_exists():
                        for item in contacts:
                            number = str(item.get("number") or "").strip()
                            name = str(item.get("name") or "").strip()
                            if number:
                                choices[f"{name} ({number})" if name else number] = number
                        recipient.configure(values=sorted(choices))
                        lookup_status.set(f"{len(contacts)} phone contact entries available")
                elif kind == "contact_choices_error":
                    dialog, lookup_status = value
                    if dialog.winfo_exists():
                        lookup_status.set("Contacts unavailable; manual entry still works")
                elif kind == "contacts_refresh":
                    self.contact_names = {
                        self.number_key(str(item.get("number") or "")): str(item.get("name") or "").strip()
                        for item in value
                        if item.get("number") and str(item.get("name") or "").strip()
                    }
                    self.redraw_conversations()
                elif kind == "contacts_refresh_error":
                    pass
                elif kind == "conversations":
                    self.conversations = value
                    self.redraw_conversations()
                    self.status.configure(text=f"Connected · {len(value)} conversations", fg="#86efac")
                    self.refresh_button.configure(state="normal")
                elif kind == "conversations_error":
                    self.status.configure(text=str(value), fg="#fca5a5")
                    self.refresh_button.configure(state="normal")
                elif kind == "messages":
                    request_id, messages = value
                    if request_id == self.request_id:
                        self.show_messages(messages)
                        self.status.configure(text=f"Connected · {len(messages)} messages", fg="#86efac")
                elif kind == "send":
                    self.send_in_progress = False
                    self.status.configure(
                        text="SMS submitted; transmission not yet confirmed",
                        fg=MUTED)
                    self.update_draft()
                    self.root.after(1500, self.check_send_status)
                elif kind == "send_error":
                    self.send_in_progress = False
                    self.status.configure(
                        text="SMS result uncertain; do not retry automatically",
                        fg="#fca5a5")
                    self.update_draft()
                    messagebox.showwarning(
                        "SMS send result",
                        "The request did not complete successfully. It may still have "
                        "been transmitted. Check its status before attempting another send.",
                        parent=self.root)
                elif kind == "send_status":
                    state = str(value.get("status", "unknown"))
                    self.status.configure(
                        text=f"SMS transmission status: {state} (not delivery confirmation)",
                        fg="#86efac" if state == "sent" else MUTED)
                elif kind == "send_status_error":
                    self.status.configure(
                        text="SMS status unavailable; do not resend automatically",
                        fg="#fca5a5")
                elif kind == "messages_error":
                    self.status.configure(text=str(value), fg="#fca5a5")
        except queue.Empty:
            pass
        self.root.after(100, self.poll)


def main() -> int:
    try:
        client = OrcSmsClient(token_from_service_manager_env())
    except (SmsClientError, ValueError) as exc:
        print(f"Unable to start TechForge Messaging: {exc}")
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
        print("\nTechForge Messaging closed.")
    finally:
        try:
            root.destroy()
        except tk.TclError:
            # The window may already have been destroyed by its close button.
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
