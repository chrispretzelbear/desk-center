"""Database settings: see where the data lives, open another database file,
create a new one, or move the current data to a new location."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk

from app.config import is_default_db_path, save_db_path
from app.database import FinanceDB, check_existing_database, default_db_path
from app.security_ui import _card, _primary_button
from app.theme import COLORS, font

DB_FILETYPES = [("Database files", "*.db *.sqlite *.sqlite3"), ("All files", "*.*")]


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve() or (a.exists() and b.exists() and a.samefile(b))
    except OSError:
        return False


class DatabaseMixin:
    """Mixin for App: the Database view and switching database files."""

    db: FinanceDB

    def show_database_settings(self) -> None:
        self._set_nav("database")
        self.header.configure(text="Database")
        self._clear_body()

        current = _card(self.body)
        current.grid(row=0, column=0, sticky="new")
        self._section_title(
            current,
            "Current database",
            "All your transactions, subscriptions and contacts are stored in this file. "
            "Attachments are kept in the folder next to it.",
        )
        self._path_row(current, "Database file", self.db.path)
        self._path_row(current, "Attachments folder", self.db.attachments_root)
        if is_default_db_path(self.db.path):
            note = "This is the default location."
        else:
            note = f"The default location is {default_db_path()}"
        ctk.CTkLabel(
            current, text=note, anchor="w", justify="left", wraplength=640,
            text_color=COLORS["muted"], font=font(12),
        ).pack(fill="x", padx=18, pady=(4, 18))

        actions = _card(self.body)
        actions.grid(row=1, column=0, sticky="new", pady=(18, 0))
        self._section_title(
            actions,
            "Use a different database",
            "The app remembers your choice and opens the same database next time. "
            "Switching never deletes anything.",
        )
        self._action_row(
            actions,
            "Open existing…",
            "Load a database file you already have, e.g. from a backup or another computer.",
            self._open_existing_database,
        )
        self._action_row(
            actions,
            "Create new…",
            "Start an empty database in a location you choose.",
            self._create_new_database,
        )
        self._action_row(
            actions,
            "Move current data…",
            "Copy this database and its attachments to a new location and use it from now on. "
            "The original file is kept as it is.",
            self._move_current_database,
        )
        if not is_default_db_path(self.db.path):
            self._action_row(
                actions,
                "Use default location",
                f"Switch back to {default_db_path()}.",
                self._use_default_database,
            )
        ctk.CTkFrame(actions, fg_color="transparent", height=10).pack()

    def _path_row(self, parent, label: str, path: Path) -> None:
        ctk.CTkLabel(
            parent, text=label, anchor="w", text_color=COLORS["muted"], font=font(12)
        ).pack(fill="x", padx=18)
        value = ctk.CTkEntry(parent, height=34, corner_radius=8, border_color=COLORS["border"], font=font(13))
        value.insert(0, str(path))
        value.configure(state="readonly")  # selectable / copyable, not editable
        value.pack(fill="x", padx=18, pady=(2, 10))

    def _action_row(self, parent, text: str, description: str, command) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=6)
        button = _primary_button(row, text, command)
        button.configure(width=190)
        button.pack(side="left")
        ctk.CTkLabel(
            row, text=description, anchor="w", justify="left", wraplength=440,
            text_color=COLORS["muted"], font=font(12),
        ).pack(side="left", fill="x", expand=True, padx=(14, 0))

    def _initial_dir(self) -> str:
        return str(self.db.path.parent)

    # ----- Actions -----
    def _open_existing_database(self) -> None:
        chosen = filedialog.askopenfilename(
            parent=self,
            title="Open existing database",
            initialdir=self._initial_dir(),
            filetypes=DB_FILETYPES,
        )
        if not chosen:
            return
        path = Path(chosen)
        try:
            check_existing_database(path)
        except Exception as exc:  # noqa: BLE001 - ValueError or SchemaTooNewError
            messagebox.showerror("Could not open database", str(exc), parent=self)
            return
        self._switch_database(path)

    def _create_new_database(self) -> None:
        chosen = filedialog.asksaveasfilename(
            parent=self,
            title="Create new database",
            initialdir=self._initial_dir(),
            initialfile="finance.db",
            defaultextension=".db",
            filetypes=DB_FILETYPES,
            confirmoverwrite=False,  # we refuse to overwrite below instead
        )
        if not chosen:
            return
        path = Path(chosen)
        if path.exists():
            messagebox.showerror(
                "Could not create database",
                f"{path.name} already exists. Pick a new file name, or use "
                "“Open existing…” to load it.",
                parent=self,
            )
            return
        self._switch_database(path)

    def _move_current_database(self) -> None:
        chosen = filedialog.asksaveasfilename(
            parent=self,
            title="Move current data to…",
            initialdir=self._initial_dir(),
            initialfile=self.db.path.name,
            defaultextension=".db",
            filetypes=DB_FILETYPES,
            confirmoverwrite=False,
        )
        if not chosen:
            return
        dest = Path(chosen)
        if _same_file(dest, self.db.path):
            messagebox.showinfo("Move current data", "That is the current database.", parent=self)
            return
        try:
            self.db.copy_to(dest)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not move data", str(exc), parent=self)
            return
        self._switch_database(
            dest,
            done_message=(
                f"Your data now lives in:\n{dest}\n\n"
                f"The original is still at:\n{self.db.path}\n"
                "You can delete it once you've checked the new copy."
            ),
            stay_unlocked=True,
        )

    def _use_default_database(self) -> None:
        path = default_db_path()
        if not path.exists() and not messagebox.askyesno(
            "Use default location",
            f"There is no database at {path} yet. Start a new empty one there?",
            parent=self,
        ):
            return
        self._switch_database(path)

    def _switch_database(
        self, path: Path, done_message: Optional[str] = None, stay_unlocked: bool = False
    ) -> None:
        """Open `path` (creating/upgrading it as needed), remember it, reload.

        A database with a password shows the lock screen, unless
        `stay_unlocked` (a copy of the data the user just unlocked).
        """
        if _same_file(path, self.db.path):
            messagebox.showinfo("Database", "That database is already open.", parent=self)
            return
        try:
            db = FinanceDB(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not open database", str(exc), parent=self)
            return
        try:
            save_db_path(db.path)
        except OSError as exc:
            messagebox.showwarning(
                "Database",
                f"Opened {db.path.name}, but could not remember it for next time:\n{exc}",
                parent=self,
            )
        self._reload_with(db, lock=not stay_unlocked)
        messagebox.showinfo("Database", done_message or f"Now using:\n{db.path}", parent=self)
