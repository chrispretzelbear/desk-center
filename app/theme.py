"""Shared visual tokens for the desktop UI."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from typing import Literal, Optional

import customtkinter as ctk

COLORS = {
    "bg": "#F3F0EA",
    "sidebar": "#1F2A24",
    "sidebar_text": "#E8E4DC",
    "sidebar_muted": "#9AA89F",
    "card": "#FFFFFF",
    "ink": "#1C2420",
    "muted": "#5C6B63",
    "accent": "#2F6F5E",
    "accent_hover": "#255A4C",
    "income": "#1B7A4E",
    "outcome": "#B33A3A",
    "border": "#D9D3C7",
    "row_alt": "#F7F5F0",
}


# Used only if Tk can't be asked yet (no root window). Tk substitutes a close
# match for any family that isn't installed.
_FALLBACK_FAMILY = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(
    sys.platform, "DejaVu Sans"
)
_family: Optional[str] = None


def ui_font_family() -> str:
    """The platform's UI font: Segoe UI on Windows, the system font on macOS,
    the desktop's default font on Linux (from Tk's TkDefaultFont)."""
    global _family
    if _family is None:
        try:
            _family = tkfont.nametofont("TkDefaultFont").actual("family")
        except (RuntimeError, tk.TclError):
            return _FALLBACK_FAMILY  # no root window yet; ask again next time
    return _family


def font(size: int, weight: Literal["normal", "bold"] = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=ui_font_family(), size=size, weight=weight)
