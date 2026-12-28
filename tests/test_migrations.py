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


def test_upgrade_applies_pending_migrations_and_backs_up(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrations.migrate(path)  # at v1
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO contacts (kind, name, created_at, updated_at)"
        " VALUES ('client', 'Ada', 'x', 'x')"
    )
    conn.commit()
    conn.close()

    def v2_add_contact_company(c: sqlite3.Connection) -> None:
        c.execute("ALTER TABLE contacts ADD COLUMN company TEXT NOT NULL DEFAULT ''")

    assert migrations.migrate(path, [*migrations.MIGRATIONS, v2_add_contact_company]) == 2
    assert _version(path) == 2
    assert "company" in _columns(path, "contacts")

    backup = migrations.backup_path(path, 1)
    assert backup.exists()
    assert _version(backup) == 1
    assert "company" not in _columns(backup, "contacts")
    bconn = sqlite3.connect(backup)
    assert bconn.execute("SELECT name FROM contacts").fetchall() == [("Ada",)]
    bconn.close()


def test_failed_migration_rolls_back_completely(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrations.migrate(path)

    def v2_half_done(c: sqlite3.Connection) -> None:
        c.execute("ALTER TABLE contacts ADD COLUMN company TEXT NOT NULL DEFAULT ''")
        raise RuntimeError("boom")

    try:
        migrations.migrate(path, [*migrations.MIGRATIONS, v2_half_done])
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected RuntimeError")

    assert _version(path) == 1
    assert "company" not in _columns(path, "contacts")


def test_migration_breaking_foreign_keys_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrations.migrate(path)

    def v2_orphan(c: sqlite3.Connection) -> None:
        c.execute(
            "INSERT INTO attachments (contact_id, original_name, stored_name,"
            " size_bytes, created_at) VALUES (999, 'a', 'a', 0, 'x')"
        )

    try:
        migrations.migrate(path, [*migrations.MIGRATIONS, v2_orphan])
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("expected IntegrityError")

    assert _version(path) == 1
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


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    for test in (
        test_fresh_database_is_at_latest_version,
        test_pre_migration_database_is_adopted_with_data,
        test_upgrade_applies_pending_migrations_and_backs_up,
        test_failed_migration_rolls_back_completely,
        test_migration_breaking_foreign_keys_is_rejected,
        test_newer_database_is_refused,
    ):
        with TemporaryDirectory() as tmp:
            test(Path(tmp))
    print("ok")
