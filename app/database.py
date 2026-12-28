"""SQLite persistence for finance, contacts, and subscriptions."""

from __future__ import annotations

import re
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, Literal, Optional

TransactionType = Literal["received", "spent"]
ContactKind = Literal["client", "collaborator", "other"]


@dataclass(frozen=True)
class Transaction:
    id: int
    type: TransactionType
    objective: str
    amount: float
    date: str  # YYYY-MM-DD
    note: str
    created_at: str


@dataclass(frozen=True)
class Contact:
    id: int
    kind: ContactKind
    name: str
    address: str
    email: str
    phone: str
    linkedin: str
    discord: str
    telegram: str
    other: str
    notes: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class Attachment:
    id: int
    contact_id: int
    original_name: str
    stored_name: str
    size_bytes: int
    created_at: str


@dataclass(frozen=True)
class Subscription:
    id: int
    app_name: str
    email: str
    card: str
    subscribed_date: str  # YYYY-MM-DD
    due_date: str  # YYYY-MM-DD
    amount: float
    created_at: str
    updated_at: str


def default_data_dir() -> Path:
    data_dir = Path.home() / ".personal_stuff_manager"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def default_db_path() -> Path:
    return default_data_dir() / "finance.db"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w.\- ()]+", "_", name, flags=re.UNICODE).strip(" ._")
    return cleaned or "attachment"


class FinanceDB:
    """Local app database (finance + contacts + subscriptions)."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.path = Path(db_path) if db_path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.attachments_root = self.path.parent / "attachments"
        self.attachments_root.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit (or roll back on error), then close it.

        sqlite3.Connection's own context manager only commits/rolls back and
        leaves the connection open, which leaks file handles.
        """
        conn = sqlite3.connect(self.path)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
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
                "CREATE INDEX IF NOT EXISTS idx_subscriptions_app ON subscriptions(app_name COLLATE NOCASE)"
            )
            conn.commit()

    # ----- Transactions -----
    def add_transaction(
        self,
        *,
        type: TransactionType,
        objective: str,
        amount: float,
        date_str: str,
        note: str = "",
    ) -> int:
        objective = objective.strip()
        note = (note or "").strip()
        if type not in ("received", "spent"):
            raise ValueError("type must be 'received' or 'spent'")
        if not objective:
            raise ValueError("objective is required")
        if amount <= 0:
            raise ValueError("amount must be greater than 0")
        self._validate_date(date_str)

        created_at = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO transactions (type, objective, amount, date, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (type, objective, float(amount), date_str, note, created_at),
            )
            conn.commit()
            return int(cur.lastrowid)

    def update_transaction(
        self,
        transaction_id: int,
        *,
        type: TransactionType,
        objective: str,
        amount: float,
        date_str: str,
        note: str = "",
    ) -> None:
        objective = objective.strip()
        note = (note or "").strip()
        if type not in ("received", "spent"):
            raise ValueError("type must be 'received' or 'spent'")
        if not objective:
            raise ValueError("objective is required")
        if amount <= 0:
            raise ValueError("amount must be greater than 0")
        self._validate_date(date_str)

        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE transactions
                SET type = ?, objective = ?, amount = ?, date = ?, note = ?
                WHERE id = ?
                """,
                (type, objective, float(amount), date_str, note, transaction_id),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError(f"transaction {transaction_id} not found")

    def delete_transaction(self, transaction_id: int) -> None:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM transactions WHERE id = ?", (transaction_id,)
            )
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError(f"transaction {transaction_id} not found")

    def get_transaction(self, transaction_id: int) -> Optional[Transaction]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM transactions WHERE id = ?", (transaction_id,)
            ).fetchone()
        return self._row_to_transaction(row) if row else None

    def list_transactions(
        self,
        *,
        year: Optional[int] = None,
        month: Optional[int] = None,
        type: Optional[TransactionType] = None,
    ) -> list[Transaction]:
        clauses: list[str] = []
        params: list[object] = []

        self._date_filter_clauses("date", year, month, clauses, params)

        if type is not None:
            clauses.append("type = ?")
            params.append(type)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM transactions {where} ORDER BY date DESC, id DESC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_transaction(row) for row in rows]

    def overview_totals(self) -> dict[str, float]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT type, COALESCE(SUM(amount), 0) AS total
                FROM transactions
                GROUP BY type
                """
            ).fetchall()
        totals = {"received": 0.0, "spent": 0.0}
        for row in rows:
            totals[row["type"]] = float(row["total"])
        totals["balance"] = totals["received"] - totals["spent"]
        return totals

    def monthly_totals(self) -> list[dict[str, float | str]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT substr(date, 1, 7) AS month,
                       SUM(CASE WHEN type = 'received' THEN amount ELSE 0 END) AS income,
                       SUM(CASE WHEN type = 'spent' THEN amount ELSE 0 END) AS outcome
                FROM transactions
                GROUP BY month
                ORDER BY month DESC
                """
            ).fetchall()
        result: list[dict[str, float | str]] = []
        for row in rows:
            income = float(row["income"] or 0)
            outcome = float(row["outcome"] or 0)
            result.append(
                {
                    "month": row["month"],
                    "income": income,
                    "outcome": outcome,
                    "balance": income - outcome,
                }
            )
        return result

    # ----- Contacts -----
    def add_contact(
        self,
        *,
        kind: ContactKind,
        name: str,
        address: str = "",
        email: str = "",
        phone: str = "",
        linkedin: str = "",
        discord: str = "",
        telegram: str = "",
        other: str = "",
        notes: str = "",
    ) -> int:
        payload = self._normalize_contact(
            kind=kind,
            name=name,
            address=address,
            email=email,
            phone=phone,
            linkedin=linkedin,
            discord=discord,
            telegram=telegram,
            other=other,
            notes=notes,
        )
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO contacts (
                    kind, name, address, email, phone, linkedin, discord, telegram,
                    other, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["kind"],
                    payload["name"],
                    payload["address"],
                    payload["email"],
                    payload["phone"],
                    payload["linkedin"],
                    payload["discord"],
                    payload["telegram"],
                    payload["other"],
                    payload["notes"],
                    now,
                    now,
                ),
            )
            conn.commit()
            contact_id = int(cur.lastrowid)
        (self.attachments_root / str(contact_id)).mkdir(parents=True, exist_ok=True)
        return contact_id

    def update_contact(
        self,
        contact_id: int,
        *,
        kind: ContactKind,
        name: str,
        address: str = "",
        email: str = "",
        phone: str = "",
        linkedin: str = "",
        discord: str = "",
        telegram: str = "",
        other: str = "",
        notes: str = "",
    ) -> None:
        payload = self._normalize_contact(
            kind=kind,
            name=name,
            address=address,
            email=email,
            phone=phone,
            linkedin=linkedin,
            discord=discord,
            telegram=telegram,
            other=other,
            notes=notes,
        )
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE contacts
                SET kind = ?, name = ?, address = ?, email = ?, phone = ?,
                    linkedin = ?, discord = ?, telegram = ?, other = ?, notes = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    payload["kind"],
                    payload["name"],
                    payload["address"],
                    payload["email"],
                    payload["phone"],
                    payload["linkedin"],
                    payload["discord"],
                    payload["telegram"],
                    payload["other"],
                    payload["notes"],
                    now,
                    contact_id,
                ),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError(f"contact {contact_id} not found")

    def delete_contact(self, contact_id: int) -> None:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError(f"contact {contact_id} not found")
        folder = self.attachments_root / str(contact_id)
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    def get_contact(self, contact_id: int) -> Optional[Contact]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM contacts WHERE id = ?", (contact_id,)
            ).fetchone()
        return self._row_to_contact(row) if row else None

    def list_contacts(
        self,
        *,
        kind: Optional[ContactKind] = None,
        query: Optional[str] = None,
    ) -> list[Contact]:
        clauses: list[str] = []
        params: list[object] = []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        if query and query.strip():
            fields = (
                "name", "email", "phone", "discord", "telegram", "linkedin", "other", "notes"
            )
            self._search_clause(fields, query, clauses, params)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM contacts {where} ORDER BY name COLLATE NOCASE ASC, id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_contact(row) for row in rows]

    def contact_counts(self) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT kind, COUNT(*) AS total FROM contacts GROUP BY kind"
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) AS total FROM contacts").fetchone()
        counts = {"client": 0, "collaborator": 0, "other": 0, "all": int(total["total"])}
        for row in rows:
            counts[row["kind"]] = int(row["total"])
        return counts

    # ----- Attachments -----
    def list_attachments(self, contact_id: int) -> list[Attachment]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM attachments
                WHERE contact_id = ?
                ORDER BY created_at DESC, id DESC
                """,
                (contact_id,),
            ).fetchall()
        return [self._row_to_attachment(row) for row in rows]

    def attachment_path(self, attachment: Attachment) -> Path:
        return self.attachments_root / str(attachment.contact_id) / attachment.stored_name

    def add_attachment(self, contact_id: int, source_path: Path | str) -> int:
        source = Path(source_path)
        if not source.is_file():
            raise ValueError("attachment file not found")
        if self.get_contact(contact_id) is None:
            raise ValueError(f"contact {contact_id} not found")

        original_name = source.name
        stored_name = f"{uuid.uuid4().hex[:12]}_{_safe_filename(original_name)}"
        dest_dir = self.attachments_root / str(contact_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / stored_name
        try:
            shutil.copy2(source, dest)
        except Exception:
            dest.unlink(missing_ok=True)  # drop any partial copy
            raise

        created_at = datetime.now().isoformat(timespec="seconds")
        size_bytes = dest.stat().st_size
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO attachments (
                        contact_id, original_name, stored_name, size_bytes, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (contact_id, original_name, stored_name, size_bytes, created_at),
                )
                conn.commit()
                return int(cur.lastrowid)
        except Exception:
            dest.unlink(missing_ok=True)
            raise

    def delete_attachment(self, attachment_id: int) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM attachments WHERE id = ?", (attachment_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"attachment {attachment_id} not found")
            attachment = self._row_to_attachment(row)
            conn.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
            conn.commit()
        path = self.attachment_path(attachment)
        path.unlink(missing_ok=True)

    def get_attachment(self, attachment_id: int) -> Optional[Attachment]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM attachments WHERE id = ?", (attachment_id,)
            ).fetchone()
        return self._row_to_attachment(row) if row else None

    # ----- Subscriptions -----
    def add_subscription(
        self,
        *,
        app_name: str,
        email: str = "",
        card: str = "",
        subscribed_date: str,
        due_date: str,
        amount: float,
    ) -> int:
        payload = self._normalize_subscription(
            app_name=app_name,
            email=email,
            card=card,
            subscribed_date=subscribed_date,
            due_date=due_date,
            amount=amount,
        )
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO subscriptions (
                    app_name, email, card, subscribed_date, due_date, amount,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["app_name"],
                    payload["email"],
                    payload["card"],
                    payload["subscribed_date"],
                    payload["due_date"],
                    payload["amount"],
                    now,
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def update_subscription(
        self,
        subscription_id: int,
        *,
        app_name: str,
        email: str = "",
        card: str = "",
        subscribed_date: str,
        due_date: str,
        amount: float,
    ) -> None:
        payload = self._normalize_subscription(
            app_name=app_name,
            email=email,
            card=card,
            subscribed_date=subscribed_date,
            due_date=due_date,
            amount=amount,
        )
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE subscriptions
                SET app_name = ?, email = ?, card = ?, subscribed_date = ?,
                    due_date = ?, amount = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    payload["app_name"],
                    payload["email"],
                    payload["card"],
                    payload["subscribed_date"],
                    payload["due_date"],
                    payload["amount"],
                    now,
                    subscription_id,
                ),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError(f"subscription {subscription_id} not found")

    def delete_subscription(self, subscription_id: int) -> None:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM subscriptions WHERE id = ?", (subscription_id,)
            )
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError(f"subscription {subscription_id} not found")

    def get_subscription(self, subscription_id: int) -> Optional[Subscription]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM subscriptions WHERE id = ?", (subscription_id,)
            ).fetchone()
        return self._row_to_subscription(row) if row else None

    def list_subscriptions(
        self,
        *,
        query: Optional[str] = None,
        due_year: Optional[int] = None,
        due_month: Optional[int] = None,
    ) -> list[Subscription]:
        clauses: list[str] = []
        params: list[object] = []

        self._date_filter_clauses("due_date", due_year, due_month, clauses, params)

        if query and query.strip():
            self._search_clause(("app_name", "email", "card"), query, clauses, params)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            f"SELECT * FROM subscriptions {where} "
            "ORDER BY due_date ASC, app_name COLLATE NOCASE ASC, id ASC"
        )
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_subscription(row) for row in rows]

    def subscription_monthly_total(self) -> float:
        """Sum of all subscription prices (treated as monthly recurring spend)."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS total FROM subscriptions"
            ).fetchone()
        return float(row["total"])

    def subscriptions_due_in_month(self, year: int, month: int) -> dict[str, float | int | list]:
        items = self.list_subscriptions(due_year=year, due_month=month)
        total = sum(item.amount for item in items)
        return {"count": len(items), "total": total, "items": items}

    def subscription_due_month_totals(self) -> list[dict[str, float | str | int]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT substr(due_date, 1, 7) AS month,
                       COUNT(*) AS count,
                       COALESCE(SUM(amount), 0) AS total
                FROM subscriptions
                GROUP BY month
                ORDER BY month ASC
                """
            ).fetchall()
        return [
            {
                "month": row["month"],
                "count": int(row["count"]),
                "total": float(row["total"]),
            }
            for row in rows
        ]

    # ----- Helpers -----
    def _normalize_subscription(
        self,
        *,
        app_name: str,
        email: str,
        card: str,
        subscribed_date: str,
        due_date: str,
        amount: float,
    ) -> dict[str, object]:
        app_name = app_name.strip()
        if not app_name:
            raise ValueError("app name is required")
        if amount <= 0:
            raise ValueError("amount must be greater than 0")
        self._validate_date(subscribed_date)
        self._validate_date(due_date)
        if due_date < subscribed_date:
            raise ValueError("due date cannot be before subscribed date")
        return {
            "app_name": app_name,
            "email": (email or "").strip(),
            "card": (card or "").strip(),
            "subscribed_date": subscribed_date.strip(),
            "due_date": due_date.strip(),
            "amount": float(amount),
        }

    @staticmethod
    def _normalize_contact(
        *,
        kind: ContactKind,
        name: str,
        address: str,
        email: str,
        phone: str,
        linkedin: str,
        discord: str,
        telegram: str,
        other: str,
        notes: str,
    ) -> dict[str, str]:
        if kind not in ("client", "collaborator", "other"):
            raise ValueError("kind must be client, collaborator, or other")
        name = name.strip()
        if not name:
            raise ValueError("name is required")
        return {
            "kind": kind,
            "name": name,
            "address": (address or "").strip(),
            "email": (email or "").strip(),
            "phone": (phone or "").strip(),
            "linkedin": (linkedin or "").strip(),
            "discord": (discord or "").strip(),
            "telegram": (telegram or "").strip(),
            "other": (other or "").strip(),
            "notes": (notes or "").strip(),
        }

    @staticmethod
    def _search_clause(
        fields: tuple[str, ...],
        query: str,
        clauses: list[str],
        params: list[object],
    ) -> None:
        """Case-insensitive substring match on any of `fields`.

        Escapes LIKE wildcards so `%`, `_` and `\\` in the query match literally.
        """
        escaped = (
            query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        pattern = f"%{escaped}%"
        clauses.append(
            "(" + " OR ".join(f"{field} LIKE ? ESCAPE '\\'" for field in fields) + ")"
        )
        params.extend([pattern] * len(fields))

    @staticmethod
    def _date_filter_clauses(
        column: str,
        year: Optional[int],
        month: Optional[int],
        clauses: list[str],
        params: list[object],
    ) -> None:
        """Filter a YYYY-MM-DD column by year and/or month.

        A month without a year matches that month in every year.
        """
        if month is not None and not 1 <= month <= 12:
            raise ValueError("month must be between 1 and 12")
        if year is not None:
            clauses.append(f"substr({column}, 1, 4) = ?")
            params.append(f"{year:04d}")
        if month is not None:
            clauses.append(f"substr({column}, 6, 2) = ?")
            params.append(f"{month:02d}")

    @staticmethod
    def _validate_date(date_str: str) -> None:
        try:
            date.fromisoformat(date_str)
        except ValueError as exc:
            raise ValueError("date must be YYYY-MM-DD") from exc

    @staticmethod
    def _row_to_transaction(row: sqlite3.Row) -> Transaction:
        return Transaction(
            id=int(row["id"]),
            type=row["type"],
            objective=row["objective"],
            amount=float(row["amount"]),
            date=row["date"],
            note=row["note"] or "",
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_contact(row: sqlite3.Row) -> Contact:
        return Contact(
            id=int(row["id"]),
            kind=row["kind"],
            name=row["name"],
            address=row["address"] or "",
            email=row["email"] or "",
            phone=row["phone"] or "",
            linkedin=row["linkedin"] or "",
            discord=row["discord"] or "",
            telegram=row["telegram"] or "",
            other=row["other"] or "",
            notes=row["notes"] or "",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_attachment(row: sqlite3.Row) -> Attachment:
        return Attachment(
            id=int(row["id"]),
            contact_id=int(row["contact_id"]),
            original_name=row["original_name"],
            stored_name=row["stored_name"],
            size_bytes=int(row["size_bytes"]),
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_subscription(row: sqlite3.Row) -> Subscription:
        return Subscription(
            id=int(row["id"]),
            app_name=row["app_name"],
            email=row["email"] or "",
            card=row["card"] or "",
            subscribed_date=row["subscribed_date"],
            due_date=row["due_date"],
            amount=float(row["amount"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
