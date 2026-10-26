"""KDE-friendly SMS viewer with confirmed, user-initiated sending.

Uses Tkinter from the system Python. Network calls run off the UI thread.
No SMS content or credentials are logged.
"""
from __future__ import annotations

from datetime import datetime
import argparse
import queue
import re
import uuid
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from .recipients import recipient_choices, search_recipients, valid_recipient

from .orc_sms import OrcSmsClient, SmsClientError, add_connection_arguments, token_from_service_manager_env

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


class RecipientPicker(tk.Toplevel):
    """Compact, local search over the existing bounded contacts response."""

    def __init__(self, parent, addresses, on_choose, on_close):
        super().__init__(parent)
        self.addresses = addresses
        self.on_choose = on_choose
        self.on_close = on_close
        self.choices = recipient_choices([], addresses)
        self.visible_choices = ()
        self.closed = False
        self.title("New SMS")
        self.configure(bg=PANEL)
        self.transient(parent)
        # Fit inside the current viewport as well as the physical X11 screen.
        width = max(1, min(440, parent.winfo_width(), parent.winfo_screenwidth() - 32))
        height = max(1, min(400, parent.winfo_height(), parent.winfo_screenheight() - 64))
        self.geometry(f"{width}x{height}")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        tk.Label(self, text="Search name or number", bg=PANEL, fg=TEXT,
                 anchor="w").grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        self.query = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.query, font=("Sans", 12))
        self.entry.grid(row=1, column=0, sticky="ew", padx=12)
        self.status = tk.StringVar(value="Loading contacts… Recent numbers available.")
        self.status_label = tk.Label(self, textvariable=self.status, bg=PANEL, fg=MUTED,
                                    anchor="w", justify="left", wraplength=max(100, width - 24))
        self.status_label.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
        self.bind("<Configure>", lambda event: self.status_label.configure(
            wraplength=max(100, event.width - 24)) if event.widget is self else None)
        results = tk.Frame(self, bg=PANEL)
        results.grid(row=3, column=0, sticky="nsew", padx=12)
        results.rowconfigure(0, weight=1)
        results.columnconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure("Picker.Treeview", background=PANEL, foreground=TEXT,
                        fieldbackground=PANEL, rowheight=48, font=("Sans", 11))
        style.map("Picker.Treeview", background=[("selected", CARD)],
                  foreground=[("selected", TEXT)])
        self.results = ttk.Treeview(results, show="tree", selectmode="browse",
                                    style="Picker.Treeview", height=3)
        self.results.column("#0", width=200, minwidth=80, stretch=True)
        self.results.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(results, orient="vertical", command=self.results.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.results.configure(yscrollcommand=scroll.set)
        horizontal = ttk.Scrollbar(results, orient="horizontal", command=self.results.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.results.configure(xscrollcommand=horizontal.set)
        buttons = tk.Frame(self, bg=PANEL)
        buttons.grid(row=4, column=0, sticky="ew", padx=12, pady=8)
        self.use_selected = ttk.Button(buttons, text="Use selected", command=self.choose_selected,
                                       state="disabled")
        self.use_selected.grid(row=0, column=0, sticky="ew")
        self.use_typed = ttk.Button(buttons, text="Use typed number", command=self.choose_typed,
                                    state="disabled")
        self.use_typed.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        buttons.columnconfigure((0, 1), weight=1)
        ttk.Button(buttons, text="Cancel", command=self.close).grid(
            row=1, column=0, columnspan=2, sticky="e", pady=(4, 0))
        self.results.bind("<<TreeviewSelect>>", self.selection_changed)
        self.results.bind("<Double-1>", lambda event: self.choose_selected())
        self.results.bind("<Return>", lambda event: self.choose_selected())
        self.entry.bind("<Down>", self.focus_results)
        self.entry.bind("<Return>", lambda event: self.choose_typed())
        self.bind("<Escape>", lambda event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.query.trace_add("write", lambda *args: self.render())
        self.render()
        self.grab_set()
        self.entry.focus_set()

    def render(self):
        self.visible_choices = search_recipients(self.choices, self.query.get())
        self.results.delete(*self.results.get_children())
        # Use row indexes for identity; duplicate names never overwrite numbers.
        from tkinter.font import Font
        font = Font(self, font=("Sans", 11))
        longest = 200
        for index, choice in enumerate(self.visible_choices):
            name = " ".join(choice.name.split()) or "Phone number"
            self.results.insert("", "end", iid=str(index), text=f"{name}\n{choice.number}")
            longest = max(longest, font.measure(name) + 32, font.measure(choice.number) + 32)
        self.results.column("#0", width=longest)
        self.use_selected.configure(state="disabled")
        self.use_typed.configure(state="normal" if valid_recipient(self.query.get()) else "disabled")

    def set_contacts(self, contacts):
        if self.closed:
            return
        self.choices = recipient_choices(contacts, self.addresses)
        self.render()  # Preserve the user's query, never auto-select a new row.
        self.status.set(f"{len(contacts)} contact entries loaded (up to 200). Select a row or type a number.")

    def contacts_unavailable(self):
        if not self.closed:
            self.status.set("Contacts unavailable. Search recent numbers or type a number.")

    def selection_changed(self, _event=None):
        self.use_selected.configure(state="normal" if self.results.selection() else "disabled")

    def focus_results(self, _event=None):
        children = self.results.get_children()
        if children:
            self.results.focus_set()
            self.results.selection_set(children[0])
            self.results.focus(children[0])
        return "break"

    def choose_selected(self):
        selected = self.results.selection()
        if not self.closed and selected:
            self.finish(self.visible_choices[int(selected[0])].number)

    def choose_typed(self):
        address = self.query.get().strip()
        if not self.closed and valid_recipient(address):
            self.finish(address)

    def finish(self, address):
        self.close()
        self.on_choose(address)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.on_close()
        self.destroy()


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
        self.recipient_picker = None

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
        if self.recipient_picker is not None:
            self.recipient_picker.lift()
            return
        addresses = [str(item.get("address") or "") for item in self.conversations]
        picker = RecipientPicker(self.root, addresses, self.compose_recipient,
                                 lambda: setattr(self, "recipient_picker", None))
        self.recipient_picker = picker
        def load_contacts():
            try:
                result = self.client.contacts(200)
            except Exception:
                result = None
            return picker, result
        self.dispatch("picker_contacts", load_contacts)

    def compose_recipient(self, address: str):
        # Selecting a recipient only opens a draft. Sending retains confirmation.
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
                if kind == "picker_contacts":
                    picker, contacts = value
                    # A closed/replaced picker must never receive a late result.
                    if picker is self.recipient_picker:
                        if contacts is None:
                            picker.contacts_unavailable()
                        else:
                            picker.set_contacts(contacts)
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
    parser = argparse.ArgumentParser(description="TechForge SMS desktop client")
    add_connection_arguments(parser)
    args = parser.parse_args()
    try:
        client = OrcSmsClient(token_from_service_manager_env(args.config), f"http://127.0.0.1:{args.port}")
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
