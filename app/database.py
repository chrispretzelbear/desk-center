"""SQLite persistence for finance, contacts, and subscriptions."""

from __future__ import annotations

import calendar
import re
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Iterator, Literal, Optional

from app.masking import mask_card_numbers
from app.migrations import LATEST_VERSION, SchemaTooNewError, migrate
from app.security import hash_password, validate_new_password, verify_password

TransactionType = Literal["received", "spent"]
ContactKind = Literal["client", "collaborator", "other"]
BillingPeriod = Literal["weekly", "monthly", "quarterly", "yearly"]

BILLING_PERIODS: tuple[str, ...] = ("weekly", "monthly", "quarterly", "yearly")
# Months per period, for the month-based ones.
_PERIOD_MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
# How many times each period's price is charged per month, on average.
_PER_MONTH = {
    "weekly": Fraction(52, 12),
    "monthly": Fraction(1),
    "quarterly": Fraction(1, 3),
    "yearly": Fraction(1, 12),
}


@dataclass(frozen=True)
class Transaction:
    id: int
    type: TransactionType
    objective: str
    amount_cents: int
    date: str  # YYYY-MM-DD
    note: str
    created_at: str

    @property
    def amount(self) -> float:
        return cents_to_amount(self.amount_cents)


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
    due_date: str  # YYYY-MM-DD, next due; rolled forward automatically
    amount_cents: int
    created_at: str
    updated_at: str
    billing_period: BillingPeriod = "monthly"
    due_day: int = 1  # day of month the user picked; anchors rollover

    @property
    def amount(self) -> float:
        return cents_to_amount(self.amount_cents)


def default_data_dir() -> Path:
    data_dir = Path.home() / ".personal_stuff_manager"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def default_db_path() -> Path:
    return default_data_dir() / "finance.db"


def attachments_dir_for(db_path: Path) -> Path:
    """Where a database keeps its attachment files: a folder next to it.

    ``finance.db`` uses ``attachments`` (the original layout); any other name
    gets its own ``<name>_attachments``, so two databases in one folder never
    share (or delete) each other's files.
    """
    db_path = Path(db_path)
    if db_path.name.lower() == "finance.db":
        return db_path.parent / "attachments"
    return db_path.parent / f"{db_path.stem}_attachments"


_SQLITE_HEADER = b"SQLite format 3\x00"
_REQUIRED_TABLES = {"transactions", "contacts"}


def check_existing_database(path: Path | str) -> None:
    """Raise ValueError unless `path` is a Personal Stuff Manager database.

    Opens the file read-only, so a wrong pick is never modified (or upgraded).
    Raises SchemaTooNewError for a database from a newer app version.
    """
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"file not found: {path}")
    try:
        with open(path, "rb") as fh:
            header = fh.read(len(_SQLITE_HEADER))
    except OSError as exc:
        raise ValueError(f"could not read {path.name}: {exc}") from exc
    if header != _SQLITE_HEADER:
        raise ValueError(f"{path.name} is not a Personal Stuff Manager database")
    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"could not read {path.name}: {exc}") from exc
    if not _REQUIRED_TABLES <= tables:
        raise ValueError(f"{path.name} is not a Personal Stuff Manager database")
    if version > LATEST_VERSION:
        raise SchemaTooNewError(
            f"{path.name} was saved by a newer version of Personal Stuff Manager "
            f"(schema v{version}, this app supports v{LATEST_VERSION}); please update the app"
        )


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w.\- ()]+", "_", name, flags=re.UNICODE).strip(" ._")
    return cleaned or "attachment"


def to_cents(amount: float | int | str | Decimal) -> int:
    """Convert a positive amount like 19.99 or "1,250.50" to integer cents.

    Rejects non-numbers, non-positive values, and more than 2 decimal places
    (rather than silently rounding what the user typed).
    """
    if isinstance(amount, bool):
        raise ValueError("amount must be a number")
    try:
        value = Decimal(str(amount).strip().replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("amount must be a number") from exc
    if not value.is_finite():
        raise ValueError("amount must be a number")
    if value <= 0:
        raise ValueError("amount must be greater than 0")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValueError("amount can have at most 2 decimal places")
    return int(cents)


def cents_to_amount(cents: int) -> float:
    return cents / 100


def _add_months(day: date, months: int, anchor_day: int) -> date:
    """Move `months` months on, landing on `anchor_day` (clamped to month end)."""
    years, month_index = divmod(day.month - 1 + months, 12)
    year, month = day.year + years, month_index + 1
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


def next_due_date(due: date, billing_period: str, due_day: int) -> date:
    """The due date one billing period after `due`."""
    if billing_period == "weekly":
        return due + timedelta(days=7)
    return _add_months(due, _PERIOD_MONTHS[billing_period], due_day)


class FinanceDB:
    """Local app database (finance + contacts + subscriptions)."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.path = Path(db_path) if db_path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.attachments_root = attachments_dir_for(self.path)
        self.attachments_root.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def copy_to(self, dest: Path | str) -> Path:
        """Copy this database and its attachments to a new file `dest`.

        The original stays untouched. Refuses to overwrite anything.
        """
        dest = Path(dest)
        if dest.exists():
            raise ValueError(f"{dest.name} already exists; pick a new file name")
        dest_attachments = attachments_dir_for(dest)
        if dest_attachments.exists() and any(dest_attachments.iterdir()):
            raise ValueError(
                f"the folder {dest_attachments.name} next to {dest.name} is not empty; "
                "pick another file name or folder"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            src = sqlite3.connect(self.path)
            try:
                target = sqlite3.connect(dest)
                try:
                    src.backup(target)  # consistent copy, even of a busy database
                finally:
                    target.close()
            finally:
                src.close()
            shutil.copytree(self.attachments_root, dest_attachments, dirs_exist_ok=True)
        except BaseException:
            dest.unlink(missing_ok=True)
            shutil.rmtree(dest_attachments, ignore_errors=True)
            raise
        return dest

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
        migrate(self.path)

    # ----- Transactions -----
    def add_transaction(
        self,
        *,
        type: TransactionType,
        objective: str,
        amount: float | int | str | Decimal,
        date_str: str,
        note: str = "",
    ) -> int:
        objective = objective.strip()
        note = (note or "").strip()
        if type not in ("received", "spent"):
            raise ValueError("type must be 'received' or 'spent'")
        if not objective:
            raise ValueError("objective is required")
        amount_cents = to_cents(amount)
        self._validate_date(date_str)

        created_at = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO transactions (type, objective, amount_cents, date, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (type, objective, amount_cents, date_str, note, created_at),
            )
            conn.commit()
            return int(cur.lastrowid)

    def update_transaction(
        self,
        transaction_id: int,
        *,
        type: TransactionType,
        objective: str,
        amount: float | int | str | Decimal,
        date_str: str,
        note: str = "",
    ) -> None:
        objective = objective.strip()
        note = (note or "").strip()
        if type not in ("received", "spent"):
            raise ValueError("type must be 'received' or 'spent'")
        if not objective:
            raise ValueError("objective is required")
        amount_cents = to_cents(amount)
        self._validate_date(date_str)

        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE transactions
                SET type = ?, objective = ?, amount_cents = ?, date = ?, note = ?
                WHERE id = ?
                """,
                (type, objective, amount_cents, date_str, note, transaction_id),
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
                SELECT type, COALESCE(SUM(amount_cents), 0) AS total
                FROM transactions
                GROUP BY type
                """
            ).fetchall()
        cents = {"received": 0, "spent": 0}
        for row in rows:
            cents[row["type"]] = int(row["total"])
        cents["balance"] = cents["received"] - cents["spent"]
        return {key: cents_to_amount(value) for key, value in cents.items()}

    def monthly_totals(self) -> list[dict[str, float | str]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT substr(date, 1, 7) AS month,
                       SUM(CASE WHEN type = 'received' THEN amount_cents ELSE 0 END) AS income,
                       SUM(CASE WHEN type = 'spent' THEN amount_cents ELSE 0 END) AS outcome
                FROM transactions
                GROUP BY month
                ORDER BY month DESC
                """
            ).fetchall()
        result: list[dict[str, float | str]] = []
        for row in rows:
            income = int(row["income"] or 0)
            outcome = int(row["outcome"] or 0)
            result.append(
                {
                    "month": row["month"],
                    "income": cents_to_amount(income),
                    "outcome": cents_to_amount(outcome),
                    "balance": cents_to_amount(income - outcome),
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
        amount: float | int | str | Decimal,
        billing_period: BillingPeriod = "monthly",
    ) -> int:
        payload = self._normalize_subscription(
            app_name=app_name,
            email=email,
            card=card,
            subscribed_date=subscribed_date,
            due_date=due_date,
            amount=amount,
            billing_period=billing_period,
        )
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO subscriptions (
                    app_name, email, card, subscribed_date, due_date, amount_cents,
                    billing_period, due_day, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["app_name"],
                    payload["email"],
                    payload["card"],
                    payload["subscribed_date"],
                    payload["due_date"],
                    payload["amount_cents"],
                    payload["billing_period"],
                    payload["due_day"],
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
        amount: float | int | str | Decimal,
        billing_period: BillingPeriod = "monthly",
    ) -> None:
        payload = self._normalize_subscription(
            app_name=app_name,
            email=email,
            card=card,
            subscribed_date=subscribed_date,
            due_date=due_date,
            amount=amount,
            billing_period=billing_period,
        )
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE subscriptions
                SET app_name = ?, email = ?, card = ?, subscribed_date = ?,
                    due_date = ?, amount_cents = ?, billing_period = ?,
                    due_day = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    payload["app_name"],
                    payload["email"],
                    payload["card"],
                    payload["subscribed_date"],
                    payload["due_date"],
                    payload["amount_cents"],
                    payload["billing_period"],
                    payload["due_day"],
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
        """Average monthly cost of all subscriptions, across billing periods.

        Yearly prices count 1/12, quarterly 1/3, weekly 52/12. Summed exactly
        and rounded to the cent once at the end.
        """
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT billing_period, SUM(amount_cents) AS total"
                " FROM subscriptions GROUP BY billing_period"
            ).fetchall()
        total = sum(
            (Fraction(int(row["total"])) * _PER_MONTH[row["billing_period"]] for row in rows),
            Fraction(0),
        )
        return cents_to_amount(int(total + Fraction(1, 2)))  # round half up

    def roll_forward_subscriptions(self, today: Optional[date] = None) -> int:
        """Advance every due date that has passed to its next one on/after today.

        Returns how many subscriptions changed. `updated_at` is left alone: it
        records user edits, not automatic rollover. No transactions are created.
        """
        today = today or date.today()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, due_date, billing_period, due_day FROM subscriptions"
                " WHERE due_date < ?",
                (today.isoformat(),),
            ).fetchall()
            for row in rows:
                due = date.fromisoformat(row["due_date"])
                while due < today:
                    due = next_due_date(due, row["billing_period"], int(row["due_day"]))
                conn.execute(
                    "UPDATE subscriptions SET due_date = ? WHERE id = ?",
                    (due.isoformat(), row["id"]),
                )
        return len(rows)

    def subscriptions_due_in_month(self, year: int, month: int) -> dict[str, float | int | list]:
        items = self.list_subscriptions(due_year=year, due_month=month)
        total = cents_to_amount(sum(item.amount_cents for item in items))
        return {"count": len(items), "total": total, "items": items}

    def subscription_due_month_totals(self) -> list[dict[str, float | str | int]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT substr(due_date, 1, 7) AS month,
                       COUNT(*) AS count,
                       COALESCE(SUM(amount_cents), 0) AS total
                FROM subscriptions
                GROUP BY month
                ORDER BY month ASC
                """
            ).fetchall()
        return [
            {
                "month": row["month"],
                "count": int(row["count"]),
                "total": cents_to_amount(int(row["total"])),
            }
            for row in rows
        ]

    # ----- App password (lock screen) -----
    _PASSWORD_KEY = "password_hash"

    def _get_setting(self, key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def has_password(self) -> bool:
        return self._get_setting(self._PASSWORD_KEY) is not None

    def check_password(self, password: str) -> bool:
        """True if `password` unlocks the app (always True when none is set)."""
        stored = self._get_setting(self._PASSWORD_KEY)
        return stored is None or verify_password(password, stored)

    def set_password(self, new_password: str, current_password: Optional[str] = None) -> None:
        """Set or change the app password.

        Changing an existing password requires the current one.
        """
        if self.has_password() and not self.check_password(current_password or ""):
            raise ValueError("current password is incorrect")
        validate_new_password(new_password)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (self._PASSWORD_KEY, hash_password(new_password)),
            )

    def remove_password(self, current_password: str) -> None:
        """Turn the lock screen off. Requires the current password."""
        if not self.has_password():
            raise ValueError("no password is set")
        if not self.check_password(current_password):
            raise ValueError("current password is incorrect")
        with self._connect() as conn:
            conn.execute("DELETE FROM settings WHERE key = ?", (self._PASSWORD_KEY,))

    # ----- Helpers -----
    def _normalize_subscription(
        self,
        *,
        app_name: str,
        email: str,
        card: str,
        subscribed_date: str,
        due_date: str,
        amount: float | int | str | Decimal,
        billing_period: str = "monthly",
    ) -> dict[str, object]:
        app_name = app_name.strip()
        if not app_name:
            raise ValueError("app name is required")
        amount_cents = to_cents(amount)
        self._validate_date(subscribed_date)
        self._validate_date(due_date)
        if due_date < subscribed_date:
            raise ValueError("due date cannot be before subscribed date")
        if billing_period not in BILLING_PERIODS:
            raise ValueError("billing period must be weekly, monthly, quarterly, or yearly")
        return {
            "app_name": app_name,
            "email": (email or "").strip(),
            # Never store a full card number; keep only the last 4 digits.
            "card": mask_card_numbers((card or "").strip()),
            "subscribed_date": subscribed_date.strip(),
            "due_date": due_date.strip(),
            "amount_cents": amount_cents,
            "billing_period": billing_period,
            "due_day": date.fromisoformat(due_date.strip()).day,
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
            amount_cents=int(row["amount_cents"]),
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
            amount_cents=int(row["amount_cents"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            billing_period=row["billing_period"],
            due_day=int(row["due_day"]),
        )
