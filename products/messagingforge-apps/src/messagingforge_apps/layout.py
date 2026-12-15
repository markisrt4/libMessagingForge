"""! @brief Construct desktop widgets and connect window callbacks."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from .theme import ACCENT, BG, BORDER, CARD, MUTED, PANEL, TEXT

if TYPE_CHECKING:
    from .desktop import MessagingWindow


def build_layout(window: MessagingWindow) -> None:
    """! @brief Populate a window before requesting bridge data.
    @param window Controller that owns the widgets.
    """
    root = window.root
    root.title("libMessagingForge")
    root.geometry("980x560")
    root.minsize(600, 350)
    root.configure(bg=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        "TF.Treeview",
        background=PANEL,
        foreground=TEXT,
        fieldbackground=PANEL,
        borderwidth=0,
        rowheight=56,
        font=("Sans", 11),
    )
    style.map("TF.Treeview", background=[("selected", CARD)], foreground=[("selected", TEXT)])
    style.configure("TF.Vertical.TScrollbar", background=CARD, troughcolor=PANEL, arrowcolor=TEXT)

    header = tk.Frame(root, bg=BG, padx=22, pady=16)
    header.pack(fill="x")
    tk.Label(header, text="libMessagingForge", bg=BG, fg=TEXT, font=("Sans", 19, "bold")).pack(
        side="left"
    )
    window.status = tk.Label(header, text="Connecting…", bg=BG, fg=MUTED, font=("Sans", 10))
    window.status.pack(side="right", padx=(14, 0))
    window.refresh_button = tk.Button(
        header,
        text="Refresh",
        command=window.refresh,
        bg=CARD,
        fg=TEXT,
        activebackground=BORDER,
        activeforeground=TEXT,
        relief="flat",
        padx=14,
        pady=7,
    )
    window.refresh_button.pack(side="right")

    body = tk.PanedWindow(
        root, orient="horizontal", bg=BG, sashwidth=6, sashrelief="flat", borderwidth=0
    )
    body.pack(fill="both", expand=True, padx=16, pady=(0, 12))

    left = tk.Frame(body, bg=PANEL)
    body.add(left, minsize=180, width=270)
    tk.Label(
        left,
        text="Conversations",
        bg=PANEL,
        fg=TEXT,
        font=("Sans", 14, "bold"),
        anchor="w",
        padx=16,
        pady=14,
    ).pack(fill="x")
    tk.Button(
        left,
        text="+ New Message",
        command=window.new_message,
        bg=ACCENT,
        fg=BG,
        activebackground=BORDER,
        relief="flat",
        padx=12,
        pady=7,
    ).pack(side="top", fill="x", padx=10, pady=(0, 8))
    window.tree = ttk.Treeview(
        left, columns=("when",), show="tree", selectmode="browse", style="TF.Treeview"
    )
    scrollbar = ttk.Scrollbar(left, orient="vertical", command=window.tree.yview)
    window.tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    window.tree.pack(side="left", fill="both", expand=True)
    window.tree.bind("<<TreeviewSelect>>", window.open_selected)

    right = tk.Frame(body, bg=PANEL)
    body.add(right, minsize=320)
    window.thread_title = tk.Label(
        right,
        text="Select a conversation",
        bg=PANEL,
        fg=TEXT,
        font=("Sans", 14, "bold"),
        anchor="w",
        padx=18,
        pady=14,
    )
    window.thread_title.pack(fill="x")
    window.messages = tk.Text(
        right,
        bg=PANEL,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        borderwidth=0,
        wrap="word",
        padx=20,
        pady=16,
        font=("Sans", 11),
        state="disabled",
        spacing3=12,
    )
    window.messages.tag_configure("meta", foreground=ACCENT, font=("Sans", 9, "bold"))
    window.messages.tag_configure("body", foreground=TEXT)
    msg_scroll = ttk.Scrollbar(right, orient="vertical", command=window.messages.yview)
    window.messages.configure(yscrollcommand=msg_scroll.set)
    msg_scroll.pack(side="right", fill="y")
    # Reserve composer space first so Text cannot push it below the window.
    composer = tk.Frame(right, bg=CARD, padx=10, pady=6)
    composer.pack(side="bottom", fill="x")
    window.draft_recipient = tk.Label(
        composer,
        text="Select a conversation to compose a draft",
        bg=CARD,
        fg=MUTED,
        anchor="w",
        font=("Sans", 10),
    )
    window.draft_recipient.pack(fill="x", pady=(0, 6))
    window.draft_text = tk.Text(
        composer,
        height=2,
        wrap="word",
        bg=PANEL,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        padx=10,
        pady=8,
        font=("Sans", 11),
        state="disabled",
    )
    window.draft_text.pack(fill="x")
    window.draft_text.bind("<KeyRelease>", window.update_draft)
    controls = tk.Frame(composer, bg=CARD)
    controls.pack(fill="x", pady=(6, 0))
    window.draft_count = tk.Label(controls, text="0 characters", bg=CARD, fg=MUTED)
    window.draft_count.pack(side="left")
    window.copy_button = tk.Button(
        controls,
        text="Copy draft",
        command=window.copy_draft,
        state="disabled",
        bg=PANEL,
        fg=TEXT,
        relief="flat",
        padx=12,
        pady=5,
    )
    window.copy_button.pack(side="right")
    window.send_button = tk.Button(
        controls,
        text="Send SMS",
        command=window.confirm_send,
        state="disabled",
        bg=ACCENT,
        fg=BG,
        relief="flat",
        padx=12,
        pady=5,
    )
    window.send_button.pack(side="right", padx=(8, 0))
    window.messages.pack(side="top", fill="both", expand=True)
    tk.Label(
        composer,
        text="SMS sends require explicit confirmation",
        bg=CARD,
        fg=MUTED,
        anchor="w",
        font=("Sans", 9),
    ).pack(fill="x", pady=(5, 0))
