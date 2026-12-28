"""Smoke tests for the finance database layer."""

from pathlib import Path

from app.database import FinanceDB


def test_overview_and_monthly(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    db.add_transaction(
        type="received",
        objective="Salary",
        amount=3000,
        date_str="2026-03-01",
        note="March pay",
    )
    db.add_transaction(
        type="spent",
        objective="Rent",
        amount=1200,
        date_str="2026-03-02",
        note="",
    )
    db.add_transaction(
        type="spent",
        objective="Groceries",
        amount=85.5,
        date_str="2026-04-05",
        note="Weekly shop",
    )

    totals = db.overview_totals()
    assert totals["received"] == 3000
    assert totals["spent"] == 1285.5
    assert totals["balance"] == 1714.5

    months = db.monthly_totals()
    assert months[0]["month"] == "2026-04"
    assert months[0]["outcome"] == 85.5
    assert months[1]["month"] == "2026-03"
    assert months[1]["income"] == 3000
    assert months[1]["outcome"] == 1200

    march = db.list_transactions(year=2026, month=3)
    assert len(march) == 2

    tx = march[0]
    db.update_transaction(
        tx.id,
        type="spent",
        objective="Rent updated",
        amount=1250,
        date_str="2026-03-02",
        note="Raised",
    )
    updated = db.get_transaction(tx.id)
    assert updated is not None
    assert updated.objective == "Rent updated"
    assert updated.amount == 1250

    db.delete_transaction(updated.id)
    assert db.get_transaction(updated.id) is None


def test_connections_are_closed(tmp_path: Path) -> None:
    import sqlite3

    opened: list[sqlite3.Connection] = []
    real_connect = sqlite3.connect

    def tracking_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    sqlite3.connect = tracking_connect
    try:
        db = FinanceDB(tmp_path / "test.db")
        tx_id = db.add_transaction(
            type="spent", objective="Coffee", amount=3, date_str="2026-03-01"
        )
        db.list_transactions()
        db.overview_totals()
        try:
            db.delete_transaction(tx_id + 999)
        except ValueError:
            pass
    finally:
        sqlite3.connect = real_connect

    assert opened, "expected FinanceDB to open connections"
    for conn in opened:
        try:
            conn.execute("SELECT 1")
        except sqlite3.ProgrammingError:
            continue  # closed, as expected
        raise AssertionError("connection left open")


def test_month_filter_without_year(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    for d in ("2025-03-10", "2026-03-02", "2026-04-05"):
        db.add_transaction(type="spent", objective=d, amount=1, date_str=d)
    db.add_subscription(
        app_name="A", subscribed_date="2024-01-01", due_date="2025-03-01", amount=1
    )
    db.add_subscription(
        app_name="B", subscribed_date="2024-01-01", due_date="2026-03-15", amount=1
    )
    db.add_subscription(
        app_name="C", subscribed_date="2024-01-01", due_date="2026-12-01", amount=1
    )

    march_any = {t.date for t in db.list_transactions(month=3)}
    assert march_any == {"2025-03-10", "2026-03-02"}
    assert [t.date for t in db.list_transactions(year=2026, month=3)] == ["2026-03-02"]
    assert len(db.list_transactions(year=2026)) == 2

    assert {s.app_name for s in db.list_subscriptions(due_month=3)} == {"A", "B"}
    assert [s.app_name for s in db.list_subscriptions(due_year=2026, due_month=3)] == ["B"]

    try:
        db.list_transactions(month=13)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for month=13")


def test_amounts_are_exact_cents(tmp_path: Path) -> None:
    from app.database import to_cents

    assert to_cents(19.99) == 1999
    assert to_cents("1,250.50") == 125050
    assert to_cents(" 0.1 ") == 10
    assert to_cents(3) == 300
    for bad, message in (
        ("abc", "number"),
        ("", "number"),
        ("nan", "number"),
        (0, "greater than 0"),
        ("-5", "greater than 0"),
        ("19.999", "2 decimal places"),
        (True, "number"),
    ):
        try:
            to_cents(bad)
        except ValueError as exc:
            assert message in str(exc), (bad, exc)
        else:
            raise AssertionError(f"expected ValueError for {bad!r}")

    db = FinanceDB(tmp_path / "test.db")
    for _ in range(10):
        db.add_transaction(type="received", objective="dime", amount=0.1, date_str="2026-01-01")
    db.add_transaction(type="spent", objective="x", amount="0.30", date_str="2026-01-02")
    totals = db.overview_totals()
    # With REAL storage, ten 0.1s sum to 0.9999999999999999.
    assert totals["received"] == 1.0
    assert totals["balance"] == 0.7
    assert db.monthly_totals()[0]["income"] == 1.0
    tx = db.list_transactions(type="spent")[0]
    assert tx.amount_cents == 30 and tx.amount == 0.3

    db.add_transaction(type="received", objective="pay", amount="3000.10", date_str="2026-01-03")
    db.add_transaction(type="spent", objective="y", amount="12.30", date_str="2026-01-03")
    # Balance is computed from integer cents, not by subtracting float totals.
    assert db.overview_totals()["balance"] == 2988.5


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        test_overview_and_monthly(Path(tmp))
    with TemporaryDirectory() as tmp:
        test_connections_are_closed(Path(tmp))
    with TemporaryDirectory() as tmp:
        test_month_filter_without_year(Path(tmp))
    with TemporaryDirectory() as tmp:
        test_amounts_are_exact_cents(Path(tmp))
    print("ok")
