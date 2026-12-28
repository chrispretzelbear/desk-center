"""Contacts / clients / collaborators views and helpers."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk

from app.database import Attachment, Contact
from app.theme import COLORS


def format_size(num: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    size = float(num)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{num} B"


def open_path(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(str(path))
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


class PeopleMixin:
    """Mixin for App: contacts list, detail form, and attachments."""

    _selected_contact_id: Optional[int]
    _contact_entries: dict

    def show_contacts(self, select_id: Optional[int] = None) -> None:
        self._set_nav("contacts")
        self.header.configure(text="Contacts")
        self._clear_body()
        self.body.grid_columnconfigure(0, weight=2)
        self.body.grid_columnconfigure(1, weight=3)
        self.body.grid_rowconfigure(0, weight=1)

        if select_id is not None:
            self._selected_contact_id = select_id
        elif not hasattr(self, "_selected_contact_id"):
            self._selected_contact_id = None

        list_wrap = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        list_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        list_wrap.grid_columnconfigure(0, weight=1)
        list_wrap.grid_rowconfigure(2, weight=1)

        detail_wrap = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        detail_wrap.grid(row=0, column=1, sticky="nsew")
        detail_wrap.grid_columnconfigure(0, weight=1)
        detail_wrap.grid_rowconfigure(0, weight=1)

        top = ctk.CTkFrame(list_wrap, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top,
            text="People",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            top,
            text="New contact",
            width=110,
            height=32,
            corner_radius=8,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._new_contact_form,
        ).grid(row=0, column=1, sticky="e")

        filters = ctk.CTkFrame(list_wrap, fg_color="transparent")
        filters.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        filters.grid_columnconfigure(0, weight=1)

        self.contact_search = ctk.CTkEntry(
            filters,
            placeholder_text="Search name, email, phone…",
            height=34,
            corner_radius=8,
            border_width=1,
            border_color=COLORS["border"],
            fg_color="#FAFAF7",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.contact_search.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.contact_search.bind("<KeyRelease>", lambda _e: self._refresh_contact_list())

        self.contact_kind_filter = ctk.StringVar(value="All kinds")
        ctk.CTkOptionMenu(
            filters,
            variable=self.contact_kind_filter,
            values=["All kinds", "client", "collaborator", "other"],
            command=lambda _v: self._refresh_contact_list(),
            width=130,
            fg_color="#E8E4DC",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["ink"],
        ).grid(row=0, column=1)

        self.contact_list = ctk.CTkScrollableFrame(list_wrap, fg_color=COLORS["card"])
        self.contact_list.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 12))
        self.contact_list.grid_columnconfigure(0, weight=1)

        self.contact_detail = ctk.CTkScrollableFrame(detail_wrap, fg_color=COLORS["card"])
        self.contact_detail.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.contact_detail.grid_columnconfigure(0, weight=1)

        self._refresh_contact_list()
        if self._selected_contact_id is None:
            self._render_contact_form(None)
        else:
            contact = self.db.get_contact(self._selected_contact_id)
            if contact is None:
                self._selected_contact_id = None
                self._render_contact_form(None)
            else:
                self._render_contact_form(contact)

    def _refresh_contact_list(self) -> None:
        if not hasattr(self, "contact_list"):
            return
        for child in self.contact_list.winfo_children():
            child.destroy()

        kind = None
        if self.contact_kind_filter.get() != "All kinds":
            kind = self.contact_kind_filter.get()  # type: ignore[assignment]
        query = self.contact_search.get().strip() or None
        contacts = self.db.list_contacts(kind=kind, query=query)

        if not contacts:
            ctk.CTkLabel(
                self.contact_list,
                text="No contacts yet. Add a client or collaborator.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=13),
                wraplength=260,
                justify="left",
            ).pack(padx=10, pady=16, anchor="w")
            return

        for i, contact in enumerate(contacts):
            selected = contact.id == self._selected_contact_id
            bg = COLORS["accent"] if selected else (COLORS["row_alt"] if i % 2 else COLORS["card"])
            text_color = "#FFFFFF" if selected else COLORS["ink"]
            muted = "#D7E5DF" if selected else COLORS["muted"]

            row = ctk.CTkFrame(self.contact_list, fg_color=bg, corner_radius=10)
            row.pack(fill="x", padx=4, pady=2)
            row.bind("<Button-1>", lambda _e, c=contact: self._select_contact(c.id))

            title = ctk.CTkLabel(
                row,
                text=contact.name,
                anchor="w",
                text_color=text_color,
                font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            )
            title.pack(fill="x", padx=12, pady=(10, 0))
            title.bind("<Button-1>", lambda _e, c=contact: self._select_contact(c.id))

            meta_bits = [contact.kind]
            if contact.email:
                meta_bits.append(contact.email)
            elif contact.phone:
                meta_bits.append(contact.phone)
            meta = ctk.CTkLabel(
                row,
                text=" · ".join(meta_bits),
                anchor="w",
                text_color=muted,
                font=ctk.CTkFont(family="Segoe UI", size=12),
            )
            meta.pack(fill="x", padx=12, pady=(2, 10))
            meta.bind("<Button-1>", lambda _e, c=contact: self._select_contact(c.id))

    def _select_contact(self, contact_id: int) -> None:
        self._selected_contact_id = contact_id
        contact = self.db.get_contact(contact_id)
        self._refresh_contact_list()
        self._render_contact_form(contact)

    def _new_contact_form(self) -> None:
        self._selected_contact_id = None
        self._refresh_contact_list()
        self._render_contact_form(None)

    def _render_contact_form(self, contact: Optional[Contact]) -> None:
        for child in self.contact_detail.winfo_children():
            child.destroy()

        title = "New contact" if contact is None else "Edit contact"
        ctk.CTkLabel(
            self.contact_detail,
            text=title,
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).pack(fill="x", padx=12, pady=(8, 12))

        self.contact_kind_var = ctk.StringVar(value=contact.kind if contact else "client")
        kind_row = ctk.CTkFrame(self.contact_detail, fg_color="transparent")
        kind_row.pack(fill="x", padx=12, pady=(0, 8))
        ctk.CTkLabel(
            kind_row,
            text="Type",
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x")
        ctk.CTkSegmentedButton(
            kind_row,
            values=["client", "collaborator", "other"],
            variable=self.contact_kind_var,
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color="#E8E4DC",
            unselected_hover_color="#DED8CC",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x", pady=(6, 0))

        fields = [
            ("name", "Name *", contact.name if contact else ""),
            ("address", "Address", contact.address if contact else ""),
            ("email", "Email", contact.email if contact else ""),
            ("phone", "Phone", contact.phone if contact else ""),
            ("linkedin", "LinkedIn", contact.linkedin if contact else ""),
            ("discord", "Discord", contact.discord if contact else ""),
            ("telegram", "Telegram", contact.telegram if contact else ""),
            ("other", "Other (Slack, website…)", contact.other if contact else ""),
        ]
        self._contact_entries = {}
        for key, label, value in fields:
            wrap = ctk.CTkFrame(self.contact_detail, fg_color="transparent")
            wrap.pack(fill="x", padx=12, pady=(0, 6))
            ctk.CTkLabel(
                wrap,
                text=label,
                anchor="w",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(fill="x")
            entry = ctk.CTkEntry(
                wrap,
                height=34,
                corner_radius=8,
                border_width=1,
                border_color=COLORS["border"],
                fg_color="#FAFAF7",
                text_color=COLORS["ink"],
                font=ctk.CTkFont(family="Segoe UI", size=13),
            )
            entry.pack(fill="x", pady=(4, 0))
            if value:
                entry.insert(0, value)
            self._contact_entries[key] = entry

        notes_wrap = ctk.CTkFrame(self.contact_detail, fg_color="transparent")
        notes_wrap.pack(fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(
            notes_wrap,
            text="Notes",
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x")
        self.contact_notes = ctk.CTkTextbox(
            notes_wrap,
            height=80,
            corner_radius=8,
            border_width=1,
            border_color=COLORS["border"],
            fg_color="#FAFAF7",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.contact_notes.pack(fill="x", pady=(4, 0))
        if contact and contact.notes:
            self.contact_notes.insert("1.0", contact.notes)

        actions = ctk.CTkFrame(self.contact_detail, fg_color="transparent")
        actions.pack(fill="x", padx=12, pady=(10, 8))

        ctk.CTkButton(
            actions,
            text="Save contact" if contact is None else "Update contact",
            height=36,
            corner_radius=8,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=lambda: self._save_contact(contact.id if contact else None),
        ).pack(side="left")

        if contact is not None:
            ctk.CTkButton(
                actions,
                text="Delete",
                height=36,
                width=80,
                corner_radius=8,
                fg_color="#F3D9D9",
                hover_color="#EBC8C8",
                text_color=COLORS["outcome"],
                font=ctk.CTkFont(family="Segoe UI", size=13),
                command=lambda: self._delete_contact(contact),
            ).pack(side="left", padx=(8, 0))

        # Attachments only for saved contacts
        docs = ctk.CTkFrame(
            self.contact_detail,
            fg_color=COLORS["row_alt"],
            corner_radius=10,
        )
        docs.pack(fill="x", padx=12, pady=(12, 16))

        docs_top = ctk.CTkFrame(docs, fg_color="transparent")
        docs_top.pack(fill="x", padx=12, pady=(12, 8))
        ctk.CTkLabel(
            docs_top,
            text="Attached documents",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        ).pack(side="left")

        if contact is None:
            ctk.CTkLabel(
                docs,
                text="Save the contact first, then attach files.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(anchor="w", padx=12, pady=(0, 12))
            return

        ctk.CTkButton(
            docs_top,
            text="Attach file",
            width=100,
            height=30,
            corner_radius=8,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda: self._attach_file(contact.id),
        ).pack(side="right")

        attachments = self.db.list_attachments(contact.id)
        if not attachments:
            ctk.CTkLabel(
                docs,
                text="No documents attached yet.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(anchor="w", padx=12, pady=(0, 12))
            return

        for att in attachments:
            self._attachment_row(docs, att)

    def _attachment_row(self, parent, att: Attachment) -> None:
        row = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=8)
        row.pack(fill="x", padx=12, pady=(0, 8))

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=10, pady=8)
        ctk.CTkLabel(
            left,
            text=att.original_name,
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        ).pack(fill="x")
        ctk.CTkLabel(
            left,
            text=f"{format_size(att.size_bytes)} · {att.created_at[:10]}",
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(fill="x")

        actions = ctk.CTkFrame(row, fg_color="transparent")
        actions.pack(side="right", padx=8, pady=8)
        ctk.CTkButton(
            actions,
            text="Open",
            width=60,
            height=28,
            corner_radius=8,
            fg_color="#E8E4DC",
            hover_color="#DED8CC",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda a=att: self._open_attachment(a),
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            actions,
            text="Remove",
            width=70,
            height=28,
            corner_radius=8,
            fg_color="#F3D9D9",
            hover_color="#EBC8C8",
            text_color=COLORS["outcome"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda a=att: self._remove_attachment(a),
        ).pack(side="left")

    def _contact_payload(self) -> dict:
        return {
            "kind": self.contact_kind_var.get(),
            "name": self._contact_entries["name"].get(),
            "address": self._contact_entries["address"].get(),
            "email": self._contact_entries["email"].get(),
            "phone": self._contact_entries["phone"].get(),
            "linkedin": self._contact_entries["linkedin"].get(),
            "discord": self._contact_entries["discord"].get(),
            "telegram": self._contact_entries["telegram"].get(),
            "other": self._contact_entries["other"].get(),
            "notes": self.contact_notes.get("1.0", "end").strip(),
        }

    def _save_contact(self, contact_id: Optional[int]) -> None:
        try:
            payload = self._contact_payload()
            if contact_id is None:
                new_id = self.db.add_contact(**payload)  # type: ignore[arg-type]
                self._selected_contact_id = new_id
            else:
                self.db.update_contact(contact_id, **payload)  # type: ignore[arg-type]
                self._selected_contact_id = contact_id
        except ValueError as exc:
            messagebox.showerror("Could not save", str(exc), parent=self)
            return
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not save", f"Unexpected error: {exc}", parent=self)
            return
        self.show_contacts(select_id=self._selected_contact_id)

    def _delete_contact(self, contact: Contact) -> None:
        ok = messagebox.askyesno(
            "Delete contact",
            f"Delete “{contact.name}” and all attached documents?",
            parent=self,
        )
        if not ok:
            return
        try:
            self.db.delete_contact(contact.id)
        except ValueError as exc:
            messagebox.showerror("Could not delete", str(exc), parent=self)
            return
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not delete", f"Unexpected error: {exc}", parent=self)
            return
        self._selected_contact_id = None
        self.show_contacts()

    def _attach_file(self, contact_id: int) -> None:
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Attach document",
            filetypes=[
                ("Documents", "*.pdf *.doc *.docx *.txt *.png *.jpg *.jpeg *.xlsx *.csv"),
                ("All files", "*.*"),
            ],
        )
        if not paths:
            return
        failures: list[str] = []
        for path in paths:
            try:
                self.db.add_attachment(contact_id, path)
            except ValueError as exc:
                failures.append(f"{Path(path).name}: {exc}")
            except OSError as exc:
                failures.append(f"{Path(path).name}: {exc.strerror or exc}")
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{Path(path).name}: unexpected error: {exc}")
        # Refresh first so any files that did attach are visible.
        self.show_contacts(select_id=contact_id)
        if failures:
            attached = len(paths) - len(failures)
            summary = f"{attached} of {len(paths)} file(s) attached." if attached else ""
            messagebox.showerror(
                "Could not attach",
                "\n".join(failures) + (f"\n\n{summary}" if summary else ""),
                parent=self,
            )

    def _open_attachment(self, att: Attachment) -> None:
        path = self.db.attachment_path(att)
        try:
            open_path(path)
        except OSError as exc:
            messagebox.showerror("Could not open file", str(exc), parent=self)

    def _remove_attachment(self, att: Attachment) -> None:
        ok = messagebox.askyesno(
            "Remove document",
            f"Remove “{att.original_name}”?",
            parent=self,
        )
        if not ok:
            return
        try:
            self.db.delete_attachment(att.id)
        except ValueError as exc:
            messagebox.showerror("Could not remove", str(exc), parent=self)
            return
        except OSError as exc:
            # The DB record is gone but the file couldn't be deleted
            # (e.g. it's open in another program on Windows).
            self.show_contacts(select_id=att.contact_id)
            messagebox.showwarning(
                "Document removed",
                f"“{att.original_name}” was removed from the contact, but its file "
                f"could not be deleted:\n{exc.strerror or exc}\n\n{exc.filename or ''}",
                parent=self,
            )
            return
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not remove", f"Unexpected error: {exc}", parent=self)
            return
        self.show_contacts(select_id=att.contact_id)
