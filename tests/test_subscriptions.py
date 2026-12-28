"""Smoke tests for subscription tracking."""

from pathlib import Path

from app.database import FinanceDB


def test_subscriptions_crud_and_monthly(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    netflix = db.add_subscription(
        app_name="Netflix",
        email="me@example.com",
        card="Visa ••4242",
        subscribed_date="2026-01-10",
        due_date="2026-12-10",
        amount=15.99,
    )
    db.add_subscription(
        app_name="ChatGPT",
        email="me@example.com",
        card="Amex ••1009",
        subscribed_date="2026-02-01",
        due_date="2026-12-01",
        amount=20.0,
    )
    db.add_subscription(
        app_name="Spotify",
        email="other@example.com",
        card="Visa ••4242",
        subscribed_date="2025-06-01",
        due_date="2027-01-05",
        amount=10.99,
    )

    assert round(db.subscription_monthly_total(), 2) == 46.98
    december = db.subscriptions_due_in_month(2026, 12)
    assert december["count"] == 2
    assert round(float(december["total"]), 2) == 35.99

    found = db.list_subscriptions(query="ChatGPT")
    assert len(found) == 1
    assert found[0].id != netflix

    db.update_subscription(
        netflix,
        app_name="Netflix Premium",
        email="me@example.com",
        card="Visa ••4242",
        subscribed_date="2026-01-10",
        due_date="2026-12-10",
        amount=22.99,
    )
    updated = db.get_subscription(netflix)
    assert updated is not None
    assert updated.app_name == "Netflix Premium"
    assert updated.amount == 22.99

    months = db.subscription_due_month_totals()
    assert months[0]["month"] == "2026-12"
    assert months[1]["month"] == "2027-01"

    db.delete_subscription(netflix)
    assert db.get_subscription(netflix) is None
    assert round(db.subscription_monthly_total(), 2) == 30.99


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        test_subscriptions_crud_and_monthly(Path(tmp))
    print("ok")
