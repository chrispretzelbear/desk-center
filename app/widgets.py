"""Shared form widgets: a muted label stacked above an input.

Each builder packs a transparent wrapper frame into `parent` (fill="x") and
returns the input widget. Defaults match the Transactions/Subscriptions
forms; the Contacts form passes its tighter spacing explicitly.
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
