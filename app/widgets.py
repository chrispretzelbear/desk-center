"""Shared widgets used across views.

- labeled_entry / labeled_textbox / labeled_segmented: a muted label stacked
  above an input. Each packs a transparent wrapper frame into `parent`
  (fill="x") and returns the input. Defaults match the Transactions and
  Subscriptions forms; the Contacts form passes its tighter spacing.
- search_entry: an unlabeled search box (caller places it).
- StatCard / stat_card_row: summary cards (caller places the row).
"""

from __future__ import annotations

from typing import Optional, Sequence

import customtkinter as ctk

from app.theme import COLORS

FONT_FAMILY = "Segoe UI"
INPUT_BG = "#FAFAF7"


def _labeled_wrap(
    parent,
    label: str,
    padx: int,
    pady: tuple[int, int],
) -> ctk.CTkFrame:
    wrap = ctk.CTkFrame(parent, fg_color="transparent")
    wrap.pack(padx=padx, fill="x", pady=pady)
    ctk.CTkLabel(
        wrap,
        text=label,
        anchor="w",
        text_color=COLORS["muted"],
        font=ctk.CTkFont(family=FONT_FAMILY, size=12),
    ).pack(fill="x")
    return wrap


def labeled_entry(
    parent,
    label: str,
    *,
    placeholder: Optional[str] = None,
    value: str = "",
    height: int = 36,
    corner_radius: int = 10,
    padx: int = 18,
    pady: tuple[int, int] = (0, 8),
    gap: int = 6,
) -> ctk.CTkEntry:
    """Label above a single-line entry, optionally prefilled with `value`."""
    wrap = _labeled_wrap(parent, label, padx, pady)
    entry = ctk.CTkEntry(
        wrap,
        placeholder_text=placeholder,
        height=height,
        corner_radius=corner_radius,
        border_width=1,
        border_color=COLORS["border"],
        fg_color=INPUT_BG,
        text_color=COLORS["ink"],
        font=ctk.CTkFont(family=FONT_FAMILY, size=13),
    )
    entry.pack(fill="x", pady=(gap, 0))
    if value:
        entry.insert(0, value)
    return entry


def labeled_textbox(
    parent,
    label: str,
    *,
    value: str = "",
    height: int = 90,
    corner_radius: int = 10,
    padx: int = 18,
    pady: tuple[int, int] = (8, 0),
    gap: int = 6,
) -> ctk.CTkTextbox:
    """Label above a multi-line textbox, optionally prefilled with `value`."""
    wrap = _labeled_wrap(parent, label, padx, pady)
    box = ctk.CTkTextbox(
        wrap,
        height=height,
        corner_radius=corner_radius,
        border_width=1,
        border_color=COLORS["border"],
        fg_color=INPUT_BG,
        text_color=COLORS["ink"],
        font=ctk.CTkFont(family=FONT_FAMILY, size=13),
    )
    box.pack(fill="x", pady=(gap, 0))
    if value:
        box.insert("1.0", value)
    return box


def labeled_segmented(
    parent,
    label: str,
    values: Sequence[str],
    variable: ctk.StringVar,
    *,
    font_size: int = 12,
    padx: int = 18,
    pady: tuple[int, int] = (0, 8),
) -> ctk.CTkSegmentedButton:
    """Label above a segmented button bound to `variable`."""
    wrap = _labeled_wrap(parent, label, padx, pady)
    button = ctk.CTkSegmentedButton(
        wrap,
        values=list(values),
        variable=variable,
        selected_color=COLORS["accent"],
        selected_hover_color=COLORS["accent_hover"],
        unselected_color="#E8E4DC",
        unselected_hover_color="#DED8CC",
        text_color=COLORS["ink"],
        font=ctk.CTkFont(family=FONT_FAMILY, size=font_size),
    )
    button.pack(fill="x", pady=(6, 0))
    return button


def search_entry(parent, placeholder: str, on_change) -> ctk.CTkEntry:
    """Unlabeled search box that calls `on_change()` on every key release.

    Not placed: the caller grids or packs it.
    """
    entry = ctk.CTkEntry(
        parent,
        placeholder_text=placeholder,
        height=34,
        corner_radius=8,
        border_width=1,
        border_color=COLORS["border"],
        fg_color=INPUT_BG,
        text_color=COLORS["ink"],
        font=ctk.CTkFont(family=FONT_FAMILY, size=13),
    )
    entry.bind("<KeyRelease>", lambda _e: on_change())
    return entry


class StatCard(ctk.CTkFrame):
    """White card with a muted title above a large coloured value."""

    def __init__(
        self,
        master,
        title: str,
        value: str,
        value_color: str,
        *,
        value_size: int = 28,
        bottom_pad: int = 18,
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
        ctk.CTkLabel(
            self,
            text=title,
            anchor="w",
            text_color=COLORS["muted"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
        ).pack(padx=18, pady=(16, 4), fill="x")
        ctk.CTkLabel(
            self,
            text=value,
            anchor="w",
            text_color=value_color,
            font=ctk.CTkFont(family=FONT_FAMILY, size=value_size, weight="bold"),
        ).pack(padx=18, pady=(0, bottom_pad), fill="x")


def stat_card_row(
    parent,
    cards: Sequence[tuple[str, str, str]],
    *,
    value_size: int = 28,
    bottom_pad: int = 18,
) -> ctk.CTkFrame:
    """Equal-width row of StatCards from (title, value, colour) tuples.

    Cards are 20px apart with no outer padding. Not placed: the caller grids it.
    """
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.grid_columnconfigure(tuple(range(len(cards))), weight=1)
    last = len(cards) - 1
    for column, (title, value, color) in enumerate(cards):
        padx = (0 if column == 0 else 10, 0 if column == last else 10)
        StatCard(
            row, title, value, color, value_size=value_size, bottom_pad=bottom_pad
        ).grid(row=0, column=column, sticky="ew", padx=padx)
    return row
