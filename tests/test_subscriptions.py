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


def test_next_due_date_keeps_the_chosen_day() -> None:
    from datetime import date

    from app.database import next_due_date

    # Monthly from the 31st clamps to short months, then returns to the 31st.
    d = date(2026, 1, 31)
    seen = []
    for _ in range(4):
        d = next_due_date(d, "monthly", 31)
        seen.append(d.isoformat())
    assert seen == ["2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31"]

    assert next_due_date(date(2026, 11, 15), "quarterly", 15) == date(2027, 2, 15)
    assert next_due_date(date(2024, 2, 29), "yearly", 29) == date(2025, 2, 28)
    assert next_due_date(date(2027, 2, 28), "yearly", 29) == date(2028, 2, 29)
    assert next_due_date(date(2026, 12, 28), "weekly", 28) == date(2027, 1, 4)


def test_roll_forward_subscriptions(tmp_path: Path) -> None:
    from datetime import date

    db = FinanceDB(tmp_path / "test.db")
    monthly = db.add_subscription(
        app_name="Gym", subscribed_date="2025-10-31", due_date="2025-10-31", amount=30
    )
    yearly = db.add_subscription(
        app_name="Domain", subscribed_date="2024-03-01", due_date="2025-03-01",
        amount=12, billing_period="yearly",
    )
    weekly = db.add_subscription(
        app_name="Box", subscribed_date="2026-12-01", due_date="2026-12-01",
        amount=10, billing_period="weekly",
    )
    future = db.add_subscription(
        app_name="Later", subscribed_date="2026-01-01", due_date="2027-01-05", amount=5
    )
    today_due = db.add_subscription(
        app_name="Today", subscribed_date="2026-01-01", due_date="2026-12-28", amount=5
    )
    before = db.get_subscription(monthly)

    assert db.roll_forward_subscriptions(date(2026, 12, 28)) == 3
    due = {i: db.get_subscription(i).due_date for i in (monthly, yearly, weekly, future, today_due)}
    assert due == {
        monthly: "2026-12-31",  # back on the 31st after passing short months
        yearly: "2027-03-01",
        weekly: "2026-12-29",  # Dec 1 + 4 weeks = Dec 29
        future: "2027-01-05",  # not yet due: untouched
        today_due: "2026-12-28",  # due today: still due, not rolled
    }
    assert db.get_subscription(monthly).updated_at == before.updated_at
    # Idempotent.
    assert db.roll_forward_subscriptions(date(2026, 12, 28)) == 0


def test_monthly_total_normalises_billing_periods(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    common = {"subscribed_date": "2026-01-01", "due_date": "2026-02-01"}
    db.add_subscription(app_name="M", amount="10.00", **common)
    db.add_subscription(app_name="Y", amount="120.00", billing_period="yearly", **common)
    db.add_subscription(app_name="Q", amount="30.00", billing_period="quarterly", **common)
    db.add_subscription(app_name="W", amount="3.00", billing_period="weekly", **common)
    # 10 + 120/12 + 30/3 + 3*52/12 = 10 + 10 + 10 + 13 = 43
    assert db.subscription_monthly_total() == 43.0

    sub = db.list_subscriptions(query="Y")[0]
    assert sub.billing_period == "yearly" and sub.due_day == 1

    db.update_subscription(
        sub.id, app_name="Y", amount="120.00", billing_period="monthly",
        subscribed_date="2026-01-01", due_date="2026-02-15",
    )
    updated = db.get_subscription(sub.id)
    assert updated.billing_period == "monthly" and updated.due_day == 15

    try:
        db.add_subscription(app_name="Bad", amount=1, billing_period="daily", **common)
    except ValueError as exc:
        assert "billing period" in str(exc)
    else:
        raise AssertionError("expected ValueError for billing_period='daily'")


def test_mask_card_numbers() -> None:
    from app.masking import mask_card_numbers

    cases = {
        "4111111111111111": "••1111",
        "Visa 4111 1111 1111 1111": "Visa ••1111",
        "Amex 3782-822463-10005 (work)": "Amex ••0005 (work)",
        "Visa ••4242": "Visa ••4242",
        "Mastercard ending 5454": "Mastercard ending 5454",
        "": "",
        "123456789012": "••9012",  # 12 digits: shortest card length
        "12345678901": "12345678901",  # 11 digits: left alone
        "1" * 22: "••1111",
        "cards 4111111111111111 and 5500000000000004": "cards ••1111 and ••0004",
    }
    for raw, expected in cases.items():
        assert mask_card_numbers(raw) == expected, raw


def test_full_card_number_is_never_stored(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    sub_id = db.add_subscription(
        app_name="Netflix", card="Visa 4111 1111 1111 1111",
        subscribed_date="2026-01-01", due_date="2026-02-01", amount=15.99,
    )
    assert db.get_subscription(sub_id).card == "Visa ••1111"
    db.update_subscription(
        sub_id, app_name="Netflix", card="5500-0000-0000-0004",
        subscribed_date="2026-01-01", due_date="2026-02-01", amount=15.99,
    )
    assert db.get_subscription(sub_id).card == "••0004"
    assert db.list_subscriptions(query="0004")[0].id == sub_id
    raw = (tmp_path / "test.db").read_bytes()
    assert b"4111 1111 1111 1111" not in raw
    assert b"5500-0000-0000-0004" not in raw


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        test_subscriptions_crud_and_monthly(Path(tmp))
    test_next_due_date_keeps_the_chosen_day()
    with TemporaryDirectory() as tmp:
        test_roll_forward_subscriptions(Path(tmp))
    with TemporaryDirectory() as tmp:
        test_monthly_total_normalises_billing_periods(Path(tmp))
    test_mask_card_numbers()
    with TemporaryDirectory() as tmp:
        test_full_card_number_is_never_stored(Path(tmp))
    print("ok")
