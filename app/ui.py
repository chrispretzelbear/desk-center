"""CustomTkinter desktop UI for Personal Stuff Manager."""

from __future__ import annotations

import calendar
import tkinter as tk
from datetime import date
from tkinter import messagebox
from typing import Optional

import customtkinter as ctk

from app.database import FinanceDB, Transaction
from app.people_ui import PeopleMixin
from app.subscriptions_ui import SubscriptionsMixin
from app.theme import COLORS


def money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def month_label(yyyy_mm: str) -> str:
    try:
        year, month = yyyy_mm.split("-")
        name = calendar.month_name[int(month)]
        return f"{name} {year}"
    except (ValueError, IndexError):
        return yyyy_mm


class StatCard(ctk.CTkFrame):
    def __init__(
        self,
        master,
        title: str,
        value: str,
        value_color: str,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
            **kwargs,
        )
        self.title_label = ctk.CTkLabel(
            self,
            text=title,
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
            anchor="w",
        )
        self.title_label.pack(padx=18, pady=(16, 4), fill="x")
        self.value_label = ctk.CTkLabel(
            self,
            text=value,
            text_color=value_color,
            font=ctk.CTkFont(family="Segoe UI", size=28, weight="bold"),
            anchor="w",
        )
        self.value_label.pack(padx=18, pady=(0, 18), fill="x")

    def set_value(self, value: str, color: Optional[str] = None) -> None:
        self.value_label.configure(text=value)
        if color:
            self.value_label.configure(text_color=color)


class App(PeopleMixin, SubscriptionsMixin, ctk.CTk):
    def __init__(self, db: Optional[FinanceDB] = None) -> None:
        super().__init__()
        self.db = db or FinanceDB()

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("green")

        self.title("Personal Stuff Manager")
        self.geometry("1180x740")
        self.minsize(980, 640)
        self.configure(fg_color=COLORS["bg"])

        self._active_nav = "overview"
        self._editing_id: Optional[int] = None
        self._selected_contact_id: Optional[int] = None
        self._editing_subscription_id: Optional[int] = None
        self._build_layout()
        self.show_overview()

        self.bind("<Control-n>", lambda _e: self.show_transactions(focus_form=True))
        self.bind("<Control-Shift-N>", lambda _e: self.show_contacts())
        self.bind("<Control-s>", lambda _e: self.show_subscriptions(focus_form=True))

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=COLORS["sidebar"])
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand = ctk.CTkLabel(
            self.sidebar,
            text="Personal Stuff\nManager",
            justify="left",
            anchor="w",
            text_color=COLORS["sidebar_text"],
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
        )
        brand.pack(padx=22, pady=(28, 6), fill="x")

        self.nav_buttons: dict[str, ctk.CTkButton] = {}

        def section_label(text: str) -> None:
            ctk.CTkLabel(
                self.sidebar,
                text=text,
                anchor="w",
                text_color=COLORS["sidebar_muted"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(padx=22, pady=(18, 8), fill="x")

        def nav_button(key: str, label: str, command) -> None:
            btn = ctk.CTkButton(
                self.sidebar,
                text=label,
                command=command,
                anchor="w",
                height=40,
                corner_radius=10,
                fg_color="transparent",
                hover_color="#2A3A32",
                text_color=COLORS["sidebar_text"],
                font=ctk.CTkFont(family="Segoe UI", size=14),
            )
            btn.pack(padx=14, pady=3, fill="x")
            self.nav_buttons[key] = btn

        section_label("Finance")
        nav_button("overview", "Overview", self.show_overview)
        nav_button("monthly", "By month", self.show_monthly)
        nav_button("transactions", "Transactions", self.show_transactions)
        nav_button("subscriptions", "Subscriptions", self.show_subscriptions)

        section_label("People")
        nav_button("contacts", "Contacts", self.show_contacts)

        tip = ctk.CTkLabel(
            self.sidebar,
            text="Ctrl+N  new transaction\nCtrl+S  subscriptions\nCtrl+Shift+N  contacts",
            anchor="w",
            justify="left",
            text_color=COLORS["sidebar_muted"],
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        tip.pack(side="bottom", padx=22, pady=22, fill="x")

        self.content = ctk.CTkFrame(self, fg_color=COLORS["bg"], corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)

        self.header = ctk.CTkLabel(
            self.content,
            text="",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=26, weight="bold"),
        )
        self.header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 8))

        self.body = ctk.CTkFrame(self.content, fg_color=COLORS["bg"])
        self.body.grid(row=1, column=0, sticky="nsew", padx=28, pady=(0, 24))

    def _set_nav(self, key: str) -> None:
        if key != self._active_nav:
            # Leaving a view abandons any in-progress edit, so returning later
            # never saves form input over a stale record.
            self._editing_id = None
            self._editing_subscription_id = None
        self._active_nav = key
        for name, btn in self.nav_buttons.items():
            if name == key:
                btn.configure(fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"])
            else:
                btn.configure(fg_color="transparent", hover_color="#2A3A32")

    def _clear_body(self) -> None:
        # Reset grid weights left by the previous view; each view sets its own.
        cols, rows = self.body.grid_size()
        for col in range(cols):
            self.body.grid_columnconfigure(col, weight=0)
        for row in range(rows):
            self.body.grid_rowconfigure(row, weight=0)
        for child in self.body.winfo_children():
            child.destroy()
        self.body.grid_columnconfigure(0, weight=1)

    # ----- Overview -----
    def show_overview(self) -> None:
        self._set_nav("overview")
        self.header.configure(text="Overview")
        self._clear_body()

        totals = self.db.overview_totals()
        balance_color = COLORS["income"] if totals["balance"] >= 0 else COLORS["outcome"]

        cards = ctk.CTkFrame(self.body, fg_color="transparent")
        cards.grid(row=0, column=0, sticky="ew")
        cards.grid_columnconfigure((0, 1, 2), weight=1)

        StatCard(cards, "Total income", money(totals["received"]), COLORS["income"]).grid(
            row=0, column=0, sticky="ew", padx=(0, 10)
        )
        StatCard(cards, "Total outcome", money(totals["spent"]), COLORS["outcome"]).grid(
            row=0, column=1, sticky="ew", padx=10
        )
        StatCard(cards, "Balance", money(totals["balance"]), balance_color).grid(
            row=0, column=2, sticky="ew", padx=(10, 0)
        )

        recent_wrap = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        recent_wrap.grid(row=1, column=0, sticky="nsew", pady=(18, 0))
        self.body.grid_rowconfigure(1, weight=1)
        recent_wrap.grid_columnconfigure(0, weight=1)
        recent_wrap.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            recent_wrap,
            text="Recent transactions",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))

        scroll = ctk.CTkScrollableFrame(recent_wrap, fg_color=COLORS["card"])
        scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 12))
        scroll.grid_columnconfigure(0, weight=1)

        recent = self.db.list_transactions()[:12]
        if not recent:
            ctk.CTkLabel(
                scroll,
                text="No transactions yet. Add one from the Transactions tab.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=14),
            ).pack(padx=12, pady=20, anchor="w")
        else:
            for i, tx in enumerate(recent):
                self._transaction_row(scroll, tx, striped=i % 2 == 1, compact=True)

    # ----- Monthly -----
    def show_monthly(self) -> None:
        self._set_nav("monthly")
        self.header.configure(text="By month")
        self._clear_body()
        self.body.grid_rowconfigure(0, weight=1)

        wrap = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        wrap.grid(row=0, column=0, sticky="nsew")
        wrap.grid_columnconfigure(0, weight=1)
        wrap.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(wrap, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        for col, text, weight in [
            (0, "Month", 2),
            (1, "Income", 1),
            (2, "Outcome", 1),
            (3, "Balance", 1),
        ]:
            header.grid_columnconfigure(col, weight=weight)
            ctk.CTkLabel(
                header,
                text=text,
                anchor="w" if col == 0 else "e",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).grid(row=0, column=col, sticky="ew", padx=6)

        scroll = ctk.CTkScrollableFrame(wrap, fg_color=COLORS["card"])
        scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 12))
        for col in range(4):
            scroll.grid_columnconfigure(col, weight=2 if col == 0 else 1)

        months = self.db.monthly_totals()
        if not months:
            ctk.CTkLabel(
                scroll,
                text="No monthly data yet. Record a few transactions first.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=14),
            ).grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=20)
            return

        for i, row in enumerate(months):
            bg = COLORS["row_alt"] if i % 2 else COLORS["card"]
            frame = ctk.CTkFrame(scroll, fg_color=bg, corner_radius=8)
            frame.grid(row=i, column=0, columnspan=4, sticky="ew", pady=2, padx=4)
            for col in range(4):
                frame.grid_columnconfigure(col, weight=2 if col == 0 else 1)

            bal = float(row["balance"])
            values = [
                (month_label(str(row["month"])), COLORS["ink"], "w"),
                (money(float(row["income"])), COLORS["income"], "e"),
                (money(float(row["outcome"])), COLORS["outcome"], "e"),
                (money(bal), COLORS["income"] if bal >= 0 else COLORS["outcome"], "e"),
            ]
            for col, (text, color, anchor) in enumerate(values):
                ctk.CTkLabel(
                    frame,
                    text=text,
                    anchor=anchor,
                    text_color=color,
                    font=ctk.CTkFont(family="Segoe UI", size=14),
                ).grid(row=0, column=col, sticky="ew", padx=10, pady=12)

    # ----- Transactions -----
    def show_transactions(self, focus_form: bool = False) -> None:
        self._set_nav("transactions")
        self.header.configure(text="Transactions")
        self._clear_body()
        self.body.grid_columnconfigure(0, weight=2)
        self.body.grid_columnconfigure(1, weight=3)
        self.body.grid_rowconfigure(0, weight=1)

        form = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        form.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        list_wrap = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        list_wrap.grid(row=0, column=1, sticky="nsew")
        list_wrap.grid_columnconfigure(0, weight=1)
        list_wrap.grid_rowconfigure(1, weight=1)

        self._build_transaction_form(form)
        self._build_transaction_list(list_wrap)

        if focus_form:
            self.objective_entry.focus_set()

    def _build_transaction_form(self, form: ctk.CTkFrame) -> None:
        title = ctk.CTkLabel(
            form,
            text="Add transaction" if self._editing_id is None else "Edit transaction",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        )
        title.pack(padx=18, pady=(18, 12), fill="x")
        self.form_title = title

        self.type_var = ctk.StringVar(value="spent")
        type_row = ctk.CTkFrame(form, fg_color="transparent")
        type_row.pack(padx=18, fill="x", pady=(0, 10))
        ctk.CTkLabel(
            type_row,
            text="Type",
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x")
        ctk.CTkSegmentedButton(
            type_row,
            values=["received", "spent"],
            variable=self.type_var,
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color="#E8E4DC",
            unselected_hover_color="#DED8CC",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        ).pack(fill="x", pady=(6, 0))

        self.objective_entry = self._labeled_entry(form, "Objective", "Salary, groceries, rent…")
        self.amount_entry = self._labeled_entry(form, "Amount", "0.00")
        self.date_entry = self._labeled_entry(form, "Date (YYYY-MM-DD)", date.today().isoformat())
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, date.today().isoformat())

        ctk.CTkLabel(
            form,
            text="Note",
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(padx=18, fill="x", pady=(8, 0))
        self.note_box = ctk.CTkTextbox(
            form,
            height=90,
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
            fg_color="#FAFAF7",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.note_box.pack(padx=18, fill="x", pady=(6, 0))

        actions = ctk.CTkFrame(form, fg_color="transparent")
        actions.pack(padx=18, pady=18, fill="x")

        self.save_btn = ctk.CTkButton(
            actions,
            text="Save transaction" if self._editing_id is None else "Update transaction",
            command=self._save_transaction,
            height=40,
            corner_radius=10,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=14),
        )
        self.save_btn.pack(side="left")

        self.cancel_btn = ctk.CTkButton(
            actions,
            text="Cancel edit",
            command=self._cancel_edit,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["muted"],
            hover_color="#EDE9E1",
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        # Hidden until editing
        if self._editing_id is not None:
            self.cancel_btn.pack(side="left", padx=(8, 0))
            current = self.db.get_transaction(self._editing_id)
            if current is None:
                # Record vanished; fall back to a clean add form.
                self._editing_id = None
                title.configure(text="Add transaction")
                self.save_btn.configure(text="Save transaction")
                self.cancel_btn.pack_forget()
            else:
                self._fill_transaction_form(current)

    def _fill_transaction_form(self, tx: Transaction) -> None:
        self.type_var.set(tx.type)
        self.objective_entry.delete(0, "end")
        self.objective_entry.insert(0, tx.objective)
        self.amount_entry.delete(0, "end")
        self.amount_entry.insert(0, f"{tx.amount:.2f}")
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, tx.date)
        self.note_box.delete("1.0", "end")
        self.note_box.insert("1.0", tx.note)

    def _labeled_entry(self, parent, label: str, placeholder: str) -> ctk.CTkEntry:
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.pack(padx=18, fill="x", pady=(0, 8))
        ctk.CTkLabel(
            wrap,
            text=label,
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x")
        entry = ctk.CTkEntry(
            wrap,
            placeholder_text=placeholder,
            height=38,
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
            fg_color="#FAFAF7",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        entry.pack(fill="x", pady=(6, 0))
        return entry

    def _build_transaction_list(self, list_wrap: ctk.CTkFrame) -> None:
        top = ctk.CTkFrame(list_wrap, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top,
            text="All transactions",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        filter_row = ctk.CTkFrame(top, fg_color="transparent")
        filter_row.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        years = sorted({int(tx.date[:4]) for tx in self.db.list_transactions()}, reverse=True)
        year_values = ["All years"] + [str(y) for y in years] if years else ["All years"]
        self.filter_year = ctk.StringVar(value="All years")
        self.filter_month = ctk.StringVar(value="All months")
        self.filter_type = ctk.StringVar(value="All types")

        ctk.CTkOptionMenu(
            filter_row,
            variable=self.filter_year,
            values=year_values,
            command=lambda _v: self._refresh_transaction_list(),
            width=120,
            fg_color="#E8E4DC",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["ink"],
        ).pack(side="left", padx=(0, 8))

        ctk.CTkOptionMenu(
            filter_row,
            variable=self.filter_month,
            values=["All months"] + [f"{i:02d} — {calendar.month_abbr[i]}" for i in range(1, 13)],
            command=lambda _v: self._refresh_transaction_list(),
            width=150,
            fg_color="#E8E4DC",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["ink"],
        ).pack(side="left", padx=(0, 8))

        ctk.CTkOptionMenu(
            filter_row,
            variable=self.filter_type,
            values=["All types", "received", "spent"],
            command=lambda _v: self._refresh_transaction_list(),
            width=120,
            fg_color="#E8E4DC",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["ink"],
        ).pack(side="left")

        self.tx_scroll = ctk.CTkScrollableFrame(list_wrap, fg_color=COLORS["card"])
        self.tx_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 12))
        self.tx_scroll.grid_columnconfigure(0, weight=1)
        self._refresh_transaction_list()

    def _refresh_transaction_list(self) -> None:
        if not hasattr(self, "tx_scroll"):
            return
        for child in self.tx_scroll.winfo_children():
            child.destroy()

        year = None
        month = None
        tx_type = None
        if self.filter_year.get() != "All years":
            year = int(self.filter_year.get())
        if self.filter_month.get() != "All months":
            month = int(self.filter_month.get().split("—")[0].strip())
        if self.filter_type.get() != "All types":
            tx_type = self.filter_type.get()  # type: ignore[assignment]

        items = self.db.list_transactions(year=year, month=month, type=tx_type)
        if not items:
            ctk.CTkLabel(
                self.tx_scroll,
                text="No transactions match these filters.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=14),
            ).pack(padx=12, pady=20, anchor="w")
            return

        for i, tx in enumerate(items):
            self._transaction_row(self.tx_scroll, tx, striped=i % 2 == 1, compact=False)

    def _transaction_row(
        self,
        parent,
        tx: Transaction,
        *,
        striped: bool,
        compact: bool,
    ) -> None:
        bg = COLORS["row_alt"] if striped else COLORS["card"]
        row = ctk.CTkFrame(parent, fg_color=bg, corner_radius=10)
        row.pack(fill="x", padx=6, pady=3)

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=12, pady=10)

        kind = "Received" if tx.type == "received" else "Spent"
        kind_color = COLORS["income"] if tx.type == "received" else COLORS["outcome"]
        amount_prefix = "+" if tx.type == "received" else "−"

        ctk.CTkLabel(
            left,
            text=tx.objective,
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=14),
        ).pack(fill="x")

        meta = f"{kind}  ·  {tx.date}"
        if tx.note and not compact:
            meta = f"{meta}  ·  {tx.note}"
        elif tx.note and compact:
            meta = f"{meta}  ·  {tx.note[:40]}{'…' if len(tx.note) > 40 else ''}"

        ctk.CTkLabel(
            left,
            text=meta,
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x", pady=(2, 0))

        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side="right", padx=12, pady=10)

        ctk.CTkLabel(
            right,
            text=f"{amount_prefix}{money(tx.amount).lstrip('-')}",
            anchor="e",
            text_color=kind_color,
            font=ctk.CTkFont(family="Segoe UI", size=15),
        ).pack(anchor="e")

        if not compact:
            actions = ctk.CTkFrame(right, fg_color="transparent")
            actions.pack(anchor="e", pady=(6, 0))
            ctk.CTkButton(
                actions,
                text="Edit",
                width=64,
                height=28,
                corner_radius=8,
                fg_color="#E8E4DC",
                hover_color="#DED8CC",
                text_color=COLORS["ink"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
                command=lambda t=tx: self._start_edit(t),
            ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                actions,
                text="Delete",
                width=70,
                height=28,
                corner_radius=8,
                fg_color="#F3D9D9",
                hover_color="#EBC8C8",
                text_color=COLORS["outcome"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
                command=lambda t=tx: self._delete_transaction(t),
            ).pack(side="left")

    def _save_transaction(self) -> None:
        try:
            amount_raw = self.amount_entry.get().strip().replace(",", "")
            amount = float(amount_raw)
            payload = dict(
                type=self.type_var.get(),  # type: ignore[arg-type]
                objective=self.objective_entry.get(),
                amount=amount,
                date_str=self.date_entry.get().strip(),
                note=self.note_box.get("1.0", "end").strip(),
            )
            if self._editing_id is None:
                self.db.add_transaction(**payload)
            else:
                self.db.update_transaction(self._editing_id, **payload)
                self._editing_id = None
        except ValueError as exc:
            messagebox.showerror("Could not save", str(exc), parent=self)
            return
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not save", f"Unexpected error: {exc}", parent=self)
            return

        self.show_transactions()

    def _start_edit(self, tx: Transaction) -> None:
        self._editing_id = tx.id
        self.show_transactions(focus_form=True)

    def _cancel_edit(self) -> None:
        self._editing_id = None
        self.show_transactions()

    def _delete_transaction(self, tx: Transaction) -> None:
        ok = messagebox.askyesno(
            "Delete transaction",
            f"Delete “{tx.objective}” ({money(tx.amount)})?",
            parent=self,
        )
        if not ok:
            return
        try:
            self.db.delete_transaction(tx.id)
        except ValueError as exc:
            messagebox.showerror("Could not delete", str(exc), parent=self)
            return
        if self._editing_id == tx.id:
            self._editing_id = None
        self.show_transactions()


def run() -> None:
    # Open (and migrate) the database before building the window, so a failure
    # is shown in a dialog instead of vanishing in the console-less EXE.
    try:
        db = FinanceDB()
    except Exception as exc:  # noqa: BLE001
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Personal Stuff Manager",
            f"Could not open your data:\n\n{exc}",
            parent=root,
        )
        root.destroy()
        return
    app = App(db)
    app.mainloop()
