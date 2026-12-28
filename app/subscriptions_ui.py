"""Subscription list management and monthly spend views."""

from __future__ import annotations

import calendar
from datetime import date
from tkinter import messagebox
from typing import Optional

import customtkinter as ctk

from app.database import BILLING_PERIODS, Subscription
from app.theme import COLORS


def money(value: float) -> str:
    return f"${value:,.2f}"


PERIOD_SUFFIX = {"weekly": "/wk", "monthly": "/mo", "quarterly": "/qtr", "yearly": "/yr"}


def month_label(yyyy_mm: str) -> str:
    try:
        year, month = yyyy_mm.split("-")
        return f"{calendar.month_name[int(month)]} {year}"
    except (ValueError, IndexError):
        return yyyy_mm


class SubscriptionsMixin:
    """Mixin for App: subscriptions CRUD and monthly spend summary."""

    _editing_subscription_id: Optional[int]

    def show_subscriptions(self, focus_form: bool = False) -> None:
        self._set_nav("subscriptions")
        self.header.configure(text="Subscriptions")
        self._clear_body()
        self.body.grid_columnconfigure(0, weight=2)
        self.body.grid_columnconfigure(1, weight=3)
        self.body.grid_rowconfigure(1, weight=1)

        if not hasattr(self, "_editing_subscription_id"):
            self._editing_subscription_id = None

        today = date.today()
        try:
            # Move passed due dates to their next billing date.
            self.db.roll_forward_subscriptions(today)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(
                "Could not update due dates", f"Unexpected error: {exc}", parent=self
            )
        monthly_total = self.db.subscription_monthly_total()
        due_this_month = self.db.subscriptions_due_in_month(today.year, today.month)

        cards = ctk.CTkFrame(self.body, fg_color="transparent")
        cards.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        cards.grid_columnconfigure((0, 1, 2), weight=1)

        self._sub_stat_card(
            cards,
            "Monthly spend (avg)",
            money(monthly_total),
            COLORS["outcome"],
            0,
        )
        self._sub_stat_card(
            cards,
            f"Due in {calendar.month_abbr[today.month]}",
            money(float(due_this_month["total"])),
            COLORS["ink"],
            1,
        )
        self._sub_stat_card(
            cards,
            "Active subscriptions",
            str(len(self.db.list_subscriptions())),
            COLORS["accent"],
            2,
        )

        form = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        form.grid(row=1, column=0, sticky="nsew", padx=(0, 12))

        list_wrap = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        list_wrap.grid(row=1, column=1, sticky="nsew")
        list_wrap.grid_columnconfigure(0, weight=1)
        list_wrap.grid_rowconfigure(2, weight=1)

        self._build_subscription_form(form)
        self._build_subscription_list(list_wrap)

        if focus_form and hasattr(self, "sub_app_entry"):
            self.sub_app_entry.focus_set()

    def _sub_stat_card(
        self,
        parent,
        title: str,
        value: str,
        color: str,
        column: int,
    ) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        pad = (0, 10) if column < 2 else (10, 0)
        if column == 1:
            pad = (10, 10)
        elif column == 0:
            pad = (0, 10)
        card.grid(row=0, column=column, sticky="ew", padx=pad)
        ctk.CTkLabel(
            card,
            text=title,
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        ).pack(padx=18, pady=(16, 4), fill="x")
        ctk.CTkLabel(
            card,
            text=value,
            anchor="w",
            text_color=color,
            font=ctk.CTkFont(family="Segoe UI", size=26, weight="bold"),
        ).pack(padx=18, pady=(0, 16), fill="x")

    def _build_subscription_form(self, form: ctk.CTkFrame) -> None:
        editing = self._editing_subscription_id is not None
        title = "Edit subscription" if editing else "Add subscription"
        ctk.CTkLabel(
            form,
            text=title,
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).pack(padx=18, pady=(18, 12), fill="x")

        self.sub_app_entry = self._sub_entry(form, "App name *", "Netflix, ChatGPT…")
        self.sub_email_entry = self._sub_entry(form, "Used email", "you@email.com")
        self.sub_card_entry = self._sub_entry(form, "Used card", "Visa ••4242")
        self.sub_subscribed_entry = self._sub_entry(
            form, "Subscribed date (YYYY-MM-DD)", date.today().isoformat()
        )
        self.sub_subscribed_entry.delete(0, "end")
        self.sub_subscribed_entry.insert(0, date.today().isoformat())
        self.sub_due_entry = self._sub_entry(
            form, "Next due date (YYYY-MM-DD)", date.today().isoformat()
        )
        self.sub_due_entry.delete(0, "end")
        self.sub_due_entry.insert(0, date.today().isoformat())
        self.sub_amount_entry = self._sub_entry(form, "Price / amount", "9.99")

        period_row = ctk.CTkFrame(form, fg_color="transparent")
        period_row.pack(padx=18, fill="x", pady=(0, 8))
        ctk.CTkLabel(
            period_row,
            text="Billed",
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x")
        self.sub_period_var = ctk.StringVar(value="monthly")
        ctk.CTkSegmentedButton(
            period_row,
            values=list(BILLING_PERIODS),
            variable=self.sub_period_var,
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color="#E8E4DC",
            unselected_hover_color="#DED8CC",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x", pady=(6, 0))

        actions = ctk.CTkFrame(form, fg_color="transparent")
        actions.pack(padx=18, pady=18, fill="x")

        self.sub_save_btn = ctk.CTkButton(
            actions,
            text="Update subscription" if editing else "Save subscription",
            command=self._save_subscription,
            height=40,
            corner_radius=10,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        self.sub_save_btn.pack(side="left")

        self.sub_cancel_btn = ctk.CTkButton(
            actions,
            text="Cancel edit",
            command=self._cancel_subscription_edit,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["muted"],
            hover_color="#EDE9E1",
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        if editing:
            self.sub_cancel_btn.pack(side="left", padx=(8, 0))

        if editing:
            current = self.db.get_subscription(self._editing_subscription_id)
            if current is not None:
                self._fill_subscription_form(current)

        # Due-month summary under the form
        summary = ctk.CTkFrame(form, fg_color=COLORS["row_alt"], corner_radius=10)
        summary.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        ctk.CTkLabel(
            summary,
            text="Spend by due month",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).pack(padx=12, pady=(12, 6), fill="x")

        months = self.db.subscription_due_month_totals()
        if not months:
            ctk.CTkLabel(
                summary,
                text="Add subscriptions to see monthly dues.",
                anchor="w",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(padx=12, pady=(0, 12), fill="x")
        else:
            for row in months:
                line = ctk.CTkFrame(summary, fg_color="transparent")
                line.pack(fill="x", padx=12, pady=2)
                ctk.CTkLabel(
                    line,
                    text=month_label(str(row["month"])),
                    anchor="w",
                    text_color=COLORS["ink"],
                    font=ctk.CTkFont(family="Segoe UI", size=12),
                ).pack(side="left")
                ctk.CTkLabel(
                    line,
                    text=f"{row['count']} · {money(float(row['total']))}",
                    anchor="e",
                    text_color=COLORS["outcome"],
                    font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                ).pack(side="right")
            ctk.CTkLabel(
                summary,
                text="",
                height=8,
            ).pack()

    def _sub_entry(self, parent, label: str, placeholder: str) -> ctk.CTkEntry:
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
            height=36,
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
            fg_color="#FAFAF7",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        entry.pack(fill="x", pady=(6, 0))
        return entry

    def _build_subscription_list(self, list_wrap: ctk.CTkFrame) -> None:
        top = ctk.CTkFrame(list_wrap, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            top,
            text="All subscriptions",
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        filters = ctk.CTkFrame(list_wrap, fg_color="transparent")
        filters.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))
        filters.grid_columnconfigure(0, weight=1)

        self.sub_search = ctk.CTkEntry(
            filters,
            placeholder_text="Search app, email, card…",
            height=34,
            corner_radius=8,
            border_width=1,
            border_color=COLORS["border"],
            fg_color="#FAFAF7",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.sub_search.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.sub_search.bind("<KeyRelease>", lambda _e: self._refresh_subscription_list())

        years = sorted(
            {int(s.due_date[:4]) for s in self.db.list_subscriptions()},
            reverse=True,
        )
        year_values = ["All years"] + [str(y) for y in years] if years else ["All years"]
        self.sub_filter_year = ctk.StringVar(value="All years")
        self.sub_filter_month = ctk.StringVar(value="All months")

        ctk.CTkOptionMenu(
            filters,
            variable=self.sub_filter_year,
            values=year_values,
            command=lambda _v: self._refresh_subscription_list(),
            width=110,
            fg_color="#E8E4DC",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["ink"],
        ).grid(row=0, column=1, padx=(0, 8))

        ctk.CTkOptionMenu(
            filters,
            variable=self.sub_filter_month,
            values=["All months"]
            + [f"{i:02d} — {calendar.month_abbr[i]}" for i in range(1, 13)],
            command=lambda _v: self._refresh_subscription_list(),
            width=140,
            fg_color="#E8E4DC",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["ink"],
        ).grid(row=0, column=2)

        self.sub_scroll = ctk.CTkScrollableFrame(list_wrap, fg_color=COLORS["card"])
        self.sub_scroll.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 12))
        self.sub_scroll.grid_columnconfigure(0, weight=1)
        self._refresh_subscription_list()

    def _refresh_subscription_list(self) -> None:
        if not hasattr(self, "sub_scroll"):
            return
        for child in self.sub_scroll.winfo_children():
            child.destroy()

        year = None
        month = None
        if self.sub_filter_year.get() != "All years":
            year = int(self.sub_filter_year.get())
        if self.sub_filter_month.get() != "All months":
            month = int(self.sub_filter_month.get().split("—")[0].strip())

        query = self.sub_search.get().strip() or None
        items = self.db.list_subscriptions(query=query, due_year=year, due_month=month)
        if not items:
            ctk.CTkLabel(
                self.sub_scroll,
                text="No subscriptions match these filters.",
                text_color=COLORS["muted"],
                font=ctk.CTkFont(family="Segoe UI", size=14),
            ).pack(padx=12, pady=20, anchor="w")
            return

        for i, sub in enumerate(items):
            self._subscription_row(self.sub_scroll, sub, striped=i % 2 == 1)

    def _subscription_row(self, parent, sub: Subscription, *, striped: bool) -> None:
        bg = COLORS["row_alt"] if striped else COLORS["card"]
        row = ctk.CTkFrame(parent, fg_color=bg, corner_radius=10)
        row.pack(fill="x", padx=6, pady=3)

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=12, pady=10)

        ctk.CTkLabel(
            left,
            text=sub.app_name,
            anchor="w",
            text_color=COLORS["ink"],
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        ).pack(fill="x")

        details = []
        if sub.email:
            details.append(sub.email)
        if sub.card:
            details.append(sub.card)
        details.append(f"since {sub.subscribed_date}")
        details.append(f"due {sub.due_date}")
        ctk.CTkLabel(
            left,
            text=" · ".join(details),
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(fill="x", pady=(2, 0))

        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side="right", padx=12, pady=10)
        ctk.CTkLabel(
            right,
            text=f"{money(sub.amount)} {PERIOD_SUFFIX.get(sub.billing_period, '')}".rstrip(),
            anchor="e",
            text_color=COLORS["outcome"],
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
        ).pack(anchor="e")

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
            command=lambda s=sub: self._start_subscription_edit(s),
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
            command=lambda s=sub: self._delete_subscription(s),
        ).pack(side="left")

    def _fill_subscription_form(self, sub: Subscription) -> None:
        self.sub_app_entry.delete(0, "end")
        self.sub_app_entry.insert(0, sub.app_name)
        self.sub_email_entry.delete(0, "end")
        self.sub_email_entry.insert(0, sub.email)
        self.sub_card_entry.delete(0, "end")
        self.sub_card_entry.insert(0, sub.card)
        self.sub_subscribed_entry.delete(0, "end")
        self.sub_subscribed_entry.insert(0, sub.subscribed_date)
        self.sub_due_entry.delete(0, "end")
        self.sub_due_entry.insert(0, sub.due_date)
        self.sub_amount_entry.delete(0, "end")
        self.sub_amount_entry.insert(0, f"{sub.amount:.2f}")
        self.sub_period_var.set(sub.billing_period)

    def _subscription_payload(self) -> dict:
        return {
            "app_name": self.sub_app_entry.get(),
            "email": self.sub_email_entry.get(),
            "card": self.sub_card_entry.get(),
            "subscribed_date": self.sub_subscribed_entry.get().strip(),
            "due_date": self.sub_due_entry.get().strip(),
            # Parsed exactly (to integer cents) by the DB layer.
            "amount": self.sub_amount_entry.get(),
            "billing_period": self.sub_period_var.get(),
        }

    def _save_subscription(self) -> None:
        try:
            payload = self._subscription_payload()
            if self._editing_subscription_id is None:
                self.db.add_subscription(**payload)
            else:
                self.db.update_subscription(self._editing_subscription_id, **payload)
                self._editing_subscription_id = None
        except ValueError as exc:
            messagebox.showerror("Could not save", str(exc), parent=self)
            return
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not save", f"Unexpected error: {exc}", parent=self)
            return
        self.show_subscriptions()

    def _start_subscription_edit(self, sub: Subscription) -> None:
        self._editing_subscription_id = sub.id
        self.show_subscriptions(focus_form=True)

    def _cancel_subscription_edit(self) -> None:
        self._editing_subscription_id = None
        self.show_subscriptions()

    def _delete_subscription(self, sub: Subscription) -> None:
        ok = messagebox.askyesno(
            "Delete subscription",
            f"Delete “{sub.app_name}” ({money(sub.amount)})?",
            parent=self,
        )
        if not ok:
            return
        try:
            self.db.delete_subscription(sub.id)
        except ValueError as exc:
            messagebox.showerror("Could not delete", str(exc), parent=self)
            return
        if self._editing_subscription_id == sub.id:
            self._editing_subscription_id = None
        self.show_subscriptions()
