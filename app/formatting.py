"""Display formatting shared by the UI views (no UI dependencies)."""

from __future__ import annotations

import calendar


def money(value: float) -> str:
    """Format dollars as "$1,234.50", with negatives as "-$1,234.50"."""
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def month_label(yyyy_mm: str) -> str:
    """Format "2026-03" as "March 2026"; return anything unparseable unchanged."""
    try:
        year, month = yyyy_mm.split("-")
        return f"{calendar.month_name[int(month)]} {year}"
    except (ValueError, IndexError):
        return yyyy_mm
