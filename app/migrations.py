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

Before migrating a database that already has a version, a backup copy is
written next to it as ``<name>.v<old version>.bak``.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Callable, Optional, Sequence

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


# Append only. Index + 1 is the schema version the migration produces.
MIGRATIONS: list[Migration] = [
    _v1_initial_schema,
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
        if current > 0:
            _backup(conn, Path(db_path), current)

        conn.execute("PRAGMA foreign_keys = OFF")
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
