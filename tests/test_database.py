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


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        test_overview_and_monthly(Path(tmp))
    print("ok")
