"""Schema migrations, tracked with SQLite's ``PRAGMA user_version``.

How to change the schema
------------------------
Append a new function to ``MIGRATIONS``. Never edit, remove, or reorder an
existing one: it has already run on users' databases. The database's
``user_version`` is the number of migrations applied so far.

Each migration:

- runs in its own transaction (``BEGIN IMMEDIATE`` ... ``COMMIT``), so a failure
  leaves the database exactly as it was;
- runs with foreign keys disabled, so SQLite's create-copy-drop-rename table
  rebuild works; ``PRAGMA foreign_key_check`` must pass before it commits;
- must use ``conn.execute`` only. ``executescript`` commits implicitly and
  would break the transaction.

Before migrating any existing database (one that has tables, including
pre-migration v0 databases), a backup copy is written next to it as
``<name>.v<old version>.bak``. Brand-new empty databases are not backed up.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Callable, Optional, Sequence

from app.masking import mask_card_numbers

Migration = Callable[[sqlite3.Connection], None]


class SchemaTooNewError(RuntimeError):
    """The database was written by a newer version of the app."""


def _v1_initial_schema(conn: sqlite3.Connection) -> None:
    # IF NOT EXISTS: databases created before migrations existed already have
    # these tables at user_version 0 and adopt version 1 unchanged.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK (type IN ('received', 'spent')),
            objective TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount > 0),
            date TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK (kind IN ('client', 'collaborator', 'other')),
            name TEXT NOT NULL,
            address TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            linkedin TEXT NOT NULL DEFAULT '',
            discord TEXT NOT NULL DEFAULT '',
            telegram TEXT NOT NULL DEFAULT '',
            other TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_contacts_name ON contacts(name COLLATE NOCASE)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
            original_name TEXT NOT NULL,
            stored_name TEXT NOT NULL,
            size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_attachments_contact ON attachments(contact_id)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_name TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '',
            card TEXT NOT NULL DEFAULT '',
            subscribed_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount > 0),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_subscriptions_due ON subscriptions(due_date)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_subscriptions_app"
        " ON subscriptions(app_name COLLATE NOCASE)"
    )


def _rebuild_with_cents(
    conn: sqlite3.Connection,
    table: str,
    create_sql: str,
    columns_before: str,
    columns_after: str,
    indexes: Sequence[str],
) -> None:
    """Rebuild `table` replacing REAL `amount` with INTEGER `amount_cents`.

    Uses SQLite's create-copy-drop-rename procedure (a CHECK constraint on
    `amount` rules out ALTER TABLE ... DROP COLUMN). Row ids and the
    AUTOINCREMENT counter are preserved, so deleted ids are never reused.
    """
    seq_row = conn.execute(
        "SELECT seq FROM sqlite_sequence WHERE name = ?", (table,)
    ).fetchone()
    conn.execute(create_sql.format(name=f"{table}_new"))
    # ROUND fixes float artifacts (19.989999... -> 1999). Amounts under half a
    # cent can't be represented; keep them at 1 cent rather than fail the
    # upgrade on the CHECK constraint.
    conn.execute(
        f"INSERT INTO {table}_new ({columns_before}, amount_cents, {columns_after}) "
        f"SELECT {columns_before}, MAX(1, CAST(ROUND(amount * 100) AS INTEGER)), "
        f"{columns_after} FROM {table}"
    )
    conn.execute(f"DROP TABLE {table}")
    conn.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
    for index_sql in indexes:
        conn.execute(index_sql)
    if seq_row is not None:
        conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
        conn.execute(
            "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (table, seq_row[0])
        )


def _v2_amounts_in_cents(conn: sqlite3.Connection) -> None:
    _rebuild_with_cents(
        conn,
        "transactions",
        """
        CREATE TABLE {name} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK (type IN ('received', 'spent')),
            objective TEXT NOT NULL,
            amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
            date TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """,
        "id, type, objective",
        "date, note, created_at",
        ["CREATE INDEX idx_transactions_date ON transactions(date)"],
    )
    _rebuild_with_cents(
        conn,
        "subscriptions",
        """
        CREATE TABLE {name} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_name TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '',
            card TEXT NOT NULL DEFAULT '',
            subscribed_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        "id, app_name, email, card, subscribed_date, due_date",
        "created_at, updated_at",
        [
            "CREATE INDEX idx_subscriptions_due ON subscriptions(due_date)",
            "CREATE INDEX idx_subscriptions_app ON subscriptions(app_name COLLATE NOCASE)",
        ],
    )


def _v3_subscription_billing_period(conn: sqlite3.Connection) -> None:
    # Existing subscriptions were already treated as monthly.
    conn.execute(
        "ALTER TABLE subscriptions ADD COLUMN billing_period TEXT NOT NULL"
        " DEFAULT 'monthly'"
        " CHECK (billing_period IN ('weekly', 'monthly', 'quarterly', 'yearly'))"
    )
    # Day of month the user chose for the due date. Rollover clamps to short
    # months but returns to this day afterwards (Jan 31 -> Feb 28 -> Mar 31).
    conn.execute(
        "ALTER TABLE subscriptions ADD COLUMN due_day INTEGER NOT NULL DEFAULT 1"
        " CHECK (due_day BETWEEN 1 AND 31)"
    )
    conn.execute(
        "UPDATE subscriptions SET due_day = CAST(substr(due_date, 9, 2) AS INTEGER)"
    )


def _v4_mask_card_numbers(conn: sqlite3.Connection) -> None:
    # Full card numbers typed into the free-text card field become "••1234".
    # migrate() enables secure_delete, so the old digits are overwritten in
    # the database file rather than left in free pages.
    rows = conn.execute("SELECT id, card FROM subscriptions").fetchall()
    for sub_id, card in rows:
        masked = mask_card_numbers(card or "")
        if masked != card:
            conn.execute("UPDATE subscriptions SET card = ? WHERE id = ?", (masked, sub_id))


def _v5_settings(conn: sqlite3.Connection) -> None:
    # App-wide key/value settings, e.g. the lock screen password hash.
    conn.execute(
        "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )


# Append only. Index + 1 is the schema version the migration produces.
MIGRATIONS: list[Migration] = [
    _v1_initial_schema,
    _v2_amounts_in_cents,
    _v3_subscription_billing_period,
    _v4_mask_card_numbers,
    _v5_settings,
]

LATEST_VERSION = len(MIGRATIONS)


def get_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def backup_path(db_path: Path, version: int) -> Path:
    return db_path.with_name(f"{db_path.name}.v{version}.bak")


def _backup(conn: sqlite3.Connection, db_path: Path, version: int) -> None:
    dest = backup_path(db_path, version)
    if dest.exists():
        return  # keep the oldest copy for this version
    target = sqlite3.connect(dest)
    try:
        conn.backup(target)
    finally:
        target.close()


def migrate(db_path: Path, migrations: Optional[Sequence[Migration]] = None) -> int:
    """Bring the database at ``db_path`` up to date. Returns the new version."""
    migrations = MIGRATIONS if migrations is None else migrations
    latest = len(migrations)
    # Autocommit mode, so the BEGIN/COMMIT below are the only transactions.
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        current = get_version(conn)
        if current > latest:
            raise SchemaTooNewError(
                f"database schema v{current} is newer than this app supports "
                f"(v{latest}); please update Personal Stuff Manager"
            )
        if current == latest:
            return current
        has_tables = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' LIMIT 1"
        ).fetchone()
        if has_tables:
            # Includes pre-migration databases (v0) — only brand-new empty
            # files skip the backup.
            _backup(conn, Path(db_path), current)

        conn.execute("PRAGMA foreign_keys = OFF")
        # Zero out deleted/overwritten content (e.g. unmasked card numbers)
        # instead of leaving it recoverable in free pages.
        conn.execute("PRAGMA secure_delete = ON")
        for version in range(current + 1, latest + 1):
            conn.execute("BEGIN IMMEDIATE")
            try:
                migrations[version - 1](conn)
                problems = conn.execute("PRAGMA foreign_key_check").fetchall()
                if problems:
                    raise sqlite3.IntegrityError(
                        f"migration to v{version} broke foreign keys: "
                        f"{[tuple(p) for p in problems[:5]]}"
                    )
                conn.execute(f"PRAGMA user_version = {version}")
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return latest
    finally:
        conn.close()
