"""Tests for schema migrations (PRAGMA user_version)."""

import sqlite3
from pathlib import Path

from app import migrations
from app.database import FinanceDB


def _version(path: Path) -> int:
    conn = sqlite3.connect(path)
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()


def _columns(path: Path, table: str) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
    finally:
        conn.close()


def test_fresh_database_is_at_latest_version(tmp_path: Path) -> None:
    path = tmp_path / "fresh.db"
    FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    # Reopening is a no-op and makes no backup.
    FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    assert not list(tmp_path.glob("*.bak"))


def test_pre_migration_database_is_adopted_with_data(tmp_path: Path) -> None:
    # A database created before migrations existed: tables present, user_version 0.
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path, isolation_level=None)
    migrations._v1_initial_schema(conn)
    conn.execute(
        "INSERT INTO transactions (type, objective, amount, date, note, created_at)"
        " VALUES ('received', 'Salary', 100, '2026-01-01', '', '2026-01-01T00:00:00')"
    )
    conn.close()
    assert _version(path) == 0

    db = FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    assert [t.objective for t in db.list_transactions()] == ["Salary"]
    # Pre-migration databases are backed up too, since later migrations
    # change data (e.g. v2's conversion to cents).
    backup = migrations.backup_path(path, 0)
    assert backup.exists()
    assert _version(backup) == 0
    assert "amount" in _columns(backup, "transactions")


def test_upgrade_applies_pending_migrations_and_backs_up(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrations.migrate(path)  # at latest
    base = migrations.LATEST_VERSION
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO contacts (kind, name, created_at, updated_at)"
        " VALUES ('client', 'Ada', 'x', 'x')"
    )
    conn.commit()
    conn.close()

    def add_contact_company(c: sqlite3.Connection) -> None:
        c.execute("ALTER TABLE contacts ADD COLUMN company TEXT NOT NULL DEFAULT ''")

    assert migrations.migrate(path, [*migrations.MIGRATIONS, add_contact_company]) == base + 1
    assert _version(path) == base + 1
    assert "company" in _columns(path, "contacts")

    backup = migrations.backup_path(path, base)
    assert backup.exists()
    assert _version(backup) == base
    assert "company" not in _columns(backup, "contacts")
    bconn = sqlite3.connect(backup)
    assert bconn.execute("SELECT name FROM contacts").fetchall() == [("Ada",)]
    bconn.close()


def test_failed_migration_rolls_back_completely(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrations.migrate(path)

    def half_done(c: sqlite3.Connection) -> None:
        c.execute("ALTER TABLE contacts ADD COLUMN company TEXT NOT NULL DEFAULT ''")
        raise RuntimeError("boom")

    try:
        migrations.migrate(path, [*migrations.MIGRATIONS, half_done])
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected RuntimeError")

    assert _version(path) == migrations.LATEST_VERSION
    assert "company" not in _columns(path, "contacts")


def test_migration_breaking_foreign_keys_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrations.migrate(path)

    def orphan(c: sqlite3.Connection) -> None:
        c.execute(
            "INSERT INTO attachments (contact_id, original_name, stored_name,"
            " size_bytes, created_at) VALUES (999, 'a', 'a', 0, 'x')"
        )

    try:
        migrations.migrate(path, [*migrations.MIGRATIONS, orphan])
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("expected IntegrityError")

    assert _version(path) == migrations.LATEST_VERSION
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM attachments").fetchone()[0] == 0
    conn.close()


def test_newer_database_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "future.db"
    conn = sqlite3.connect(path)
    conn.execute(f"PRAGMA user_version = {migrations.LATEST_VERSION + 1}")
    conn.close()

    try:
        FinanceDB(path)
    except migrations.SchemaTooNewError:
        pass
    else:
        raise AssertionError("expected SchemaTooNewError")
    assert _version(path) == migrations.LATEST_VERSION + 1


def test_v2_converts_amounts_to_cents(tmp_path: Path) -> None:
    path = tmp_path / "v1.db"
    migrations.migrate(path, migrations.MIGRATIONS[:1])
    conn = sqlite3.connect(path)
    # Float artifacts like 0.1 + 0.2 and 19.989999 must round to the right cent.
    for i, amount in enumerate((19.99, 0.1 + 0.2, 85.5, 19.989999999, 0.004), start=1):
        conn.execute(
            "INSERT INTO transactions (type, objective, amount, date, note, created_at)"
            " VALUES ('spent', ?, ?, '2026-01-01', '', 'x')",
            (f"t{i}", amount),
        )
    conn.execute(
        "INSERT INTO subscriptions (app_name, subscribed_date, due_date, amount,"
        " created_at, updated_at) VALUES ('Netflix', '2026-01-01', '2026-02-01', 15.99, 'x', 'x')"
    )
    # Delete the last transaction so the AUTOINCREMENT counter is ahead of max(id).
    conn.execute("INSERT INTO transactions (type, objective, amount, date, note, created_at)"
                 " VALUES ('spent', 'gone', 1, '2026-01-01', '', 'x')")
    conn.execute("DELETE FROM transactions WHERE objective = 'gone'")
    conn.commit()
    conn.close()

    db = FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    assert migrations.backup_path(path, 1).exists()
    assert "amount" not in _columns(path, "transactions")
    assert "amount_cents" in _columns(path, "subscriptions")

    by_name = {t.objective: t.amount_cents for t in db.list_transactions()}
    assert by_name == {"t1": 1999, "t2": 30, "t3": 8550, "t4": 1999, "t5": 1}
    assert [s.amount_cents for s in db.list_subscriptions()] == [1599]

    # Ids keep counting past the deleted row instead of reusing it.
    new_id = db.add_transaction(type="spent", objective="new", amount=1, date_str="2026-01-02")
    assert new_id == 7

    # Indexes were recreated.
    conn = sqlite3.connect(path)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    conn.close()
    assert {"idx_transactions_date", "idx_subscriptions_due", "idx_subscriptions_app"} <= names


def test_v3_adds_billing_period_and_due_day(tmp_path: Path) -> None:
    path = tmp_path / "v2.db"
    migrations.migrate(path, migrations.MIGRATIONS[:2])
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO subscriptions (app_name, subscribed_date, due_date, amount_cents,"
        " created_at, updated_at) VALUES ('Netflix', '2026-01-31', '2027-01-31', 1599, 'x', 'x')"
    )
    conn.commit()
    conn.close()

    db = FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    assert migrations.backup_path(path, 2).exists()
    sub = db.list_subscriptions()[0]
    assert sub.billing_period == "monthly"
    assert sub.due_day == 31
    assert sub.amount_cents == 1599


def test_v4_masks_stored_card_numbers(tmp_path: Path) -> None:
    path = tmp_path / "v3.db"
    migrations.migrate(path, migrations.MIGRATIONS[:3])
    conn = sqlite3.connect(path)
    for name, card in (("A", "Visa 4111 1111 1111 1111"), ("B", "Amex ••0005"), ("C", "")):
        conn.execute(
            "INSERT INTO subscriptions (app_name, card, subscribed_date, due_date,"
            " amount_cents, created_at, updated_at)"
            " VALUES (?, ?, '2026-01-01', '2026-02-01', 100, 'x', 'x')",
            (name, card),
        )
    conn.commit()
    conn.close()
    assert b"4111 1111 1111 1111" in path.read_bytes()

    db = FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    cards = {s.app_name: s.card for s in db.list_subscriptions()}
    assert cards == {"A": "Visa ••1111", "B": "Amex ••0005", "C": ""}
    # The old digits are gone from the file itself. (migrate() also enables
    # secure_delete as a safeguard for cases where rows get moved, which this
    # small table doesn't exercise.)
    assert b"4111 1111 1111 1111" not in path.read_bytes()
    # The pre-upgrade backup still has them; README tells users about this.
    assert b"4111 1111 1111 1111" in migrations.backup_path(path, 3).read_bytes()


def test_v5_adds_settings_table(tmp_path: Path) -> None:
    path = tmp_path / "v4.db"
    migrations.migrate(path, migrations.MIGRATIONS[:4])
    db = FinanceDB(path)
    assert _version(path) == migrations.LATEST_VERSION
    assert migrations.backup_path(path, 4).exists()
    assert _columns(path, "settings") == ["key", "value"]
    assert not db.has_password()


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    for test in (
        test_fresh_database_is_at_latest_version,
        test_pre_migration_database_is_adopted_with_data,
        test_upgrade_applies_pending_migrations_and_backs_up,
        test_failed_migration_rolls_back_completely,
        test_migration_breaking_foreign_keys_is_rejected,
        test_newer_database_is_refused,
        test_v2_converts_amounts_to_cents,
        test_v3_adds_billing_period_and_due_day,
        test_v4_masks_stored_card_numbers,
        test_v5_adds_settings_table,
    ):
        with TemporaryDirectory() as tmp:
            test(Path(tmp))
    print("ok")
