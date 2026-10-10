"""KDE-friendly, read-only desktop SMS viewer.

Uses Tkinter from the system Python. Network calls run off the UI thread.
No SMS content or credentials are logged.
"""
from __future__ import annotations

from datetime import datetime
import queue
import threading
import tkinter as tk
from tkinter import ttk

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
        self.active_thread: int | None = None
        self.request_id = 0

        root.title("TechForge Messaging")
        root.geometry("1100x700")
        root.minsize(720, 450)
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
        body.add(left, minsize=240, width=340)
        tk.Label(left, text="Conversations", bg=PANEL, fg=TEXT,
                 font=("Sans", 14, "bold"), anchor="w", padx=16,
                 pady=14).pack(fill="x")
        self.tree = ttk.Treeview(left, columns=("when",), show="tree",
                                 selectmode="browse", style="TF.Treeview")
        scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.open_selected)

        right = tk.Frame(body, bg=PANEL)
        body.add(right, minsize=380)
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
        self.messages.pack(fill="both", expand=True)
        tk.Label(right, text="READ ONLY  •  Sending is disabled until verified",
                 bg=CARD, fg=MUTED, anchor="w", padx=18, pady=10,
                 font=("Sans", 9)).pack(fill="x")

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

    def refresh(self):
        self.status.configure(text="Loading conversations…", fg=MUTED)
        self.refresh_button.configure(state="disabled")
        self.dispatch("conversations", self.client.conversations, 200)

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
        self.request_id += 1
        request_id = self.request_id
        self.thread_title.configure(text=conversation_label(item))
        self.show_messages([])
        self.status.configure(text="Loading messages…", fg=MUTED)
        self.dispatch("messages", lambda: (request_id, self.client.messages(thread_id, 200)))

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
                if kind == "conversations":
                    self.conversations = value
                    self.tree.delete(*self.tree.get_children())
                    for index, item in enumerate(value):
                        self.tree.insert("", "end", iid=str(index),
                                         text=f"  {conversation_label(item)}\n  {format_timestamp(item.get('date'))}")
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
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
