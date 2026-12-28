"""Tests for shared display formatting."""

from app.formatting import money, month_label


def test_money() -> None:
    assert money(0) == "$0.00"
    assert money(15.99) == "$15.99"
    assert money(1234567.5) == "$1,234,567.50"
    assert money(-1250.5) == "-$1,250.50"


def test_month_label() -> None:
    assert month_label("2026-03") == "March 2026"
    assert month_label("2026-12") == "December 2026"
    for raw in ("", "2026", "2026-13", "2026-xx", "a-b-c"):
        assert month_label(raw) == raw


if __name__ == "__main__":
    test_money()
    test_month_label()
    print("ok")
