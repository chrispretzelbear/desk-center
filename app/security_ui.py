"""Lock screen and password settings (set / change / remove)."""

from __future__ import annotations

from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

from app.security import MIN_PASSWORD_LENGTH
from app.theme import COLORS, font
from app.widgets import labeled_entry

PASSWORD_CHAR = "•"


def _card(parent) -> ctk.CTkFrame:
    return ctk.CTkFrame(
        parent,
        fg_color=COLORS["card"],
        corner_radius=14,
        border_width=1,
        border_color=COLORS["border"],
    )


def _primary_button(parent, text: str, command: Callable[[], None]) -> ctk.CTkButton:
    return ctk.CTkButton(
        parent,
        text=text,
        command=command,
        height=40,
        corner_radius=10,
        fg_color=COLORS["accent"],
        hover_color=COLORS["accent_hover"],
        font=font(14, "bold"),
    )


class SecurityMixin:
    """Mixin for App: startup lock screen and the Password settings view."""

    # ----- Lock screen -----
    def _show_lock_screen(self, on_unlock: Callable[[], None]) -> None:
        """Cover the window with a password prompt; call `on_unlock` on success.

        Placed (not gridded) so it leaves the root grid untouched for the main
        layout built after unlocking.
        """
        self._lock_frame = ctk.CTkFrame(self, fg_color=COLORS["sidebar"], corner_radius=0)
        self._lock_frame.place(relx=0, rely=0, relwidth=1, relheight=1)

        card = _card(self._lock_frame)
        card.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            card,
            text="Personal Stuff Manager",
            anchor="w",
            text_color=COLORS["ink"],
            font=font(20, "bold"),
        ).pack(fill="x", padx=28, pady=(26, 4))
        ctk.CTkLabel(
            card,
            text="Enter your password to unlock.",
            anchor="w",
            text_color=COLORS["muted"],
            font=font(13),
        ).pack(fill="x", padx=28, pady=(0, 14))

        self._unlock_entry = labeled_entry(
            card, "Password", show=PASSWORD_CHAR, padx=28, pady=(0, 4)
        )
        self._unlock_entry.configure(width=300)
        self._unlock_error = ctk.CTkLabel(
            card, text="", anchor="w", text_color=COLORS["outcome"], font=font(12)
        )
        self._unlock_error.pack(fill="x", padx=28)

        def attempt(_event=None) -> None:
            if self.db.check_password(self._unlock_entry.get()):
                self._lock_frame.destroy()
                on_unlock()
            else:
                self._unlock_entry.delete(0, "end")
                self._unlock_error.configure(text="Incorrect password. Try again.")
                self._unlock_entry.focus_set()

        _primary_button(card, "Unlock", attempt).pack(fill="x", padx=28, pady=(8, 10))
        ctk.CTkLabel(
            card,
            text=str(self.db.path),
            anchor="w",
            wraplength=300,
            justify="left",
            text_color=COLORS["muted"],
            font=font(11),
        ).pack(fill="x", padx=28)
        # Opening another file reveals nothing from this one, so it's safe to
        # offer here — and it's the way out if this password is forgotten.
        ctk.CTkButton(
            card,
            text="Open another database…",
            command=self._open_existing_database,
            height=30,
            fg_color="transparent",
            hover_color=COLORS["row_alt"],
            text_color=COLORS["accent"],
            font=font(12),
        ).pack(anchor="w", padx=20, pady=(2, 20))
        self._unlock_entry.bind("<Return>", attempt)
        self._unlock_entry.focus_set()

    # ----- Password settings view -----
    def show_password_settings(self) -> None:
        self._set_nav("password")
        self.header.configure(text="Password")
        self._clear_body()

        card = _card(self.body)
        card.grid(row=0, column=0, sticky="nw")

        if self.db.has_password():
            self._build_change_password(card)
            remove_card = _card(self.body)
            remove_card.grid(row=1, column=0, sticky="nw", pady=(18, 0))
            self._build_remove_password(remove_card)
        else:
            self._build_set_password(card)

    def _section_title(self, parent, title: str, subtitle: str) -> None:
        ctk.CTkLabel(
            parent, text=title, anchor="w", text_color=COLORS["ink"], font=font(16, "bold")
        ).pack(fill="x", padx=18, pady=(18, 2))
        ctk.CTkLabel(
            parent,
            text=subtitle,
            anchor="w",
            justify="left",
            wraplength=420,
            text_color=COLORS["muted"],
            font=font(12),
        ).pack(fill="x", padx=18, pady=(0, 12))

    def _password_entry(self, parent, label: str) -> ctk.CTkEntry:
        entry = labeled_entry(parent, label, show=PASSWORD_CHAR)
        entry.configure(width=320)
        return entry

    def _build_set_password(self, card: ctk.CTkFrame) -> None:
        self._section_title(
            card,
            "Set a password",
            "The app will ask for it every time it starts. This locks the app; "
            "it does not encrypt your data file. "
            f"At least {MIN_PASSWORD_LENGTH} characters.",
        )
        new = self._password_entry(card, "New password")
        confirm = self._password_entry(card, "Confirm new password")

        def save() -> None:
            if new.get() != confirm.get():
                messagebox.showerror("Could not set password", "The passwords don't match.", parent=self)
                return
            try:
                self.db.set_password(new.get())
            except ValueError as exc:
                messagebox.showerror("Could not set password", str(exc), parent=self)
                return
            messagebox.showinfo("Password set", "The app will ask for this password at startup.", parent=self)
            self.show_password_settings()

        _primary_button(card, "Set password", save).pack(anchor="w", padx=18, pady=(8, 18))
        new.focus_set()

    def _build_change_password(self, card: ctk.CTkFrame) -> None:
        self._section_title(
            card,
            "Change password",
            f"Enter your current password, then the new one (at least {MIN_PASSWORD_LENGTH} characters).",
        )
        current = self._password_entry(card, "Current password")
        new = self._password_entry(card, "New password")
        confirm = self._password_entry(card, "Confirm new password")

        def save() -> None:
            if new.get() != confirm.get():
                messagebox.showerror("Could not change password", "The new passwords don't match.", parent=self)
                return
            try:
                self.db.set_password(new.get(), current_password=current.get())
            except ValueError as exc:
                messagebox.showerror("Could not change password", str(exc), parent=self)
                return
            messagebox.showinfo("Password changed", "Your new password is active.", parent=self)
            self.show_password_settings()

        _primary_button(card, "Change password", save).pack(anchor="w", padx=18, pady=(8, 18))
        current.focus_set()

    def _build_remove_password(self, card: ctk.CTkFrame) -> None:
        self._section_title(
            card,
            "Remove password",
            "The app will open without asking for a password.",
        )
        current = self._password_entry(card, "Current password")

        def remove() -> None:
            if not self.db.check_password(current.get()):
                messagebox.showerror("Could not remove password", "current password is incorrect", parent=self)
                return
            if not messagebox.askyesno(
                "Remove password", "Open the app without a password from now on?", parent=self
            ):
                return
            try:
                self.db.remove_password(current.get())
            except ValueError as exc:
                messagebox.showerror("Could not remove password", str(exc), parent=self)
                return
            self.show_password_settings()

        ctk.CTkButton(
            card,
            text="Remove password",
            command=remove,
            height=36,
            corner_radius=8,
            fg_color="#F3D9D9",
            hover_color="#EBC8C8",
            text_color=COLORS["outcome"],
            font=font(13),
        ).pack(anchor="w", padx=18, pady=(8, 18))
