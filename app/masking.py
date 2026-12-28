"""Masking for sensitive values stored in free-text fields."""

from __future__ import annotations

import re

# 12+ digits, optionally separated by spaces or dashes: long enough to be a
# payment card number (12-19 digits), short enough to leave "••4242" alone.
_CARD_NUMBER = re.compile(r"(?<!\d)\d(?:[ -]*\d){11,}(?!\d)")


def mask_card_numbers(text: str) -> str:
    """Replace card-number-like digit runs with "••" + their last 4 digits.

    "Visa 4111 1111 1111 1111" -> "Visa ••1111"; "Visa ••4242" is unchanged.
    """

    def _mask(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group())
        return f"••{digits[-4:]}"

    return _CARD_NUMBER.sub(_mask, text)
