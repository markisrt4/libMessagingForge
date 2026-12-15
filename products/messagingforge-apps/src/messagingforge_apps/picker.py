"""! @brief Search contacts and choose a recipient without submitting a message."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from messagingforge.recipients import (
    Recipient,
    recipient_choices,
    search_recipients,
    valid_recipient,
)

from .theme import CARD, MUTED, PANEL, TEXT


class RecipientPicker(tk.Toplevel):
    """! @brief Compact, local search over the existing bounded contacts response."""

    def __init__(
        self,
        parent: tk.Tk,
        addresses: list[str],
        on_choose: Callable[[str], None],
        on_close: Callable[[], None],
    ) -> None:
        """! @brief Initialize the instance with its dependencies.
        @param self Current instance.
        @param parent Owning Tk window.
        @param addresses Known conversation numbers.
        @param on_choose Callback receiving the selected number.
        @param on_close Callback invoked on dismissal.
        """
        super().__init__(parent)
        self.addresses = addresses
        self.on_choose = on_choose
        self.on_close = on_close
        self.choices = recipient_choices([], addresses)
        self.visible_choices: tuple[Recipient, ...] = ()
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
        tk.Label(self, text="Search name or number", bg=PANEL, fg=TEXT, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=12, pady=(8, 4)
        )
        self.query = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.query, font=("Sans", 12))
        self.entry.grid(row=1, column=0, sticky="ew", padx=12)
        self.status = tk.StringVar(value="Loading contacts… Recent numbers available.")
        self.status_label = tk.Label(
            self,
            textvariable=self.status,
            bg=PANEL,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=max(100, width - 24),
        )
        self.status_label.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
        self.bind(
            "<Configure>",
            lambda event: (
                self.status_label.configure(wraplength=max(100, event.width - 24))
                if event.widget is self
                else None
            ),
        )
        results = tk.Frame(self, bg=PANEL)
        results.grid(row=3, column=0, sticky="nsew", padx=12)
        results.rowconfigure(0, weight=1)
        results.columnconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure(
            "Picker.Treeview",
            background=PANEL,
            foreground=TEXT,
            fieldbackground=PANEL,
            rowheight=48,
            font=("Sans", 11),
        )
        style.map(
            "Picker.Treeview", background=[("selected", CARD)], foreground=[("selected", TEXT)]
        )
        self.results = ttk.Treeview(
            results, show="tree", selectmode="browse", style="Picker.Treeview", height=3
        )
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
        self.use_selected = ttk.Button(
            buttons, text="Use selected", command=self.choose_selected, state="disabled"
        )
        self.use_selected.grid(row=0, column=0, sticky="ew")
        self.use_typed = ttk.Button(
            buttons, text="Use typed number", command=self.choose_typed, state="disabled"
        )
        self.use_typed.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        buttons.columnconfigure((0, 1), weight=1)
        ttk.Button(buttons, text="Cancel", command=self.close).grid(
            row=1, column=0, columnspan=2, sticky="e", pady=(4, 0)
        )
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

    def render(self) -> None:
        """! @brief Refresh the filtered list and typed number action.
        @param self Current instance.
        """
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
        self.use_typed.configure(
            state="normal" if valid_recipient(self.query.get()) else "disabled"
        )

    def set_contacts(self, contacts: list[dict[str, Any]]) -> None:
        """! @brief Merge phone contacts with known conversation addresses.
        @param self Current instance.
        @param contacts Phone contact records.
        """
        if self.closed:
            return
        self.choices = recipient_choices(contacts, self.addresses)
        self.render()  # Preserve the user's query, never auto-select a new row.
        self.status.set(
            f"{len(contacts)} contact entries loaded (up to 200). Select a row or type a number."
        )

    def contacts_unavailable(self) -> None:
        """! @brief Keep manual entry available after a lookup failure.
        @param self Current instance.
        """
        if not self.closed:
            self.status.set("Contacts unavailable. Search recent numbers or type a number.")

    def selection_changed(self, _event: object = None) -> None:
        """! @brief Update actions for the selected result.
        @param self Current instance.
        @param _event Optional Tk event.
        """
        self.use_selected.configure(state="normal" if self.results.selection() else "disabled")

    def focus_results(self, _event: object = None) -> str:
        """! @brief Move keyboard focus into search results.
        @param self Current instance.
        @param _event Optional Tk event.
        @return Tk event propagation marker.
        """
        children = self.results.get_children()
        if children:
            self.results.focus_set()
            self.results.selection_set(children[0])
            self.results.focus(children[0])
        return "break"

    def choose_selected(self) -> None:
        """! @brief Accept the highlighted recipient.
        @param self Current instance.
        """
        selected = self.results.selection()
        if not self.closed and selected:
            self.finish(self.visible_choices[int(selected[0])].number)

    def choose_typed(self) -> None:
        """! @brief Accept a manually entered number.
        @param self Current instance.
        """
        address = self.query.get().strip()
        if not self.closed and valid_recipient(address):
            self.finish(address)

    def finish(self, address: str) -> None:
        """! @brief Return a valid address to the composer and dismiss the picker.
        @param self Current instance.
        @param address Destination phone number.
        """
        self.close()
        self.on_choose(address)

    def close(self) -> None:
        """! @brief Dismiss the picker and notify its owner.
        @param self Current instance.
        """
        if self.closed:
            return
        self.closed = True
        self.on_close()
        self.destroy()
