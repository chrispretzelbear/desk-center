"""Tests for choosing the database location (config, open, create, move)."""

import sqlite3
from pathlib import Path

import pytest

import app.config as config
from app.database import FinanceDB, attachments_dir_for, check_existing_database
from app.migrations import LATEST_VERSION, SchemaTooNewError


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the config file and default database into a temp folder."""
    data = tmp_path / "home" / ".personal_stuff_manager"
    data.mkdir(parents=True)
    monkeypatch.setattr(config, "config_file", lambda: data / "config.json")
    monkeypatch.setattr(config, "default_db_path", lambda: data / "finance.db")
    return data


def test_config_defaults_and_remembers(home: Path, tmp_path: Path) -> None:
    assert config.load_db_path() == home / "finance.db"

    chosen = tmp_path / "Dropbox" / "money.db"
    config.save_db_path(chosen)
    assert config.load_db_path() == chosen.resolve()

    # Going back to the default removes the setting instead of storing it.
    config.save_db_path(home / "finance.db")
    assert config.load_db_path() == home / "finance.db"
    assert "db_path" not in (home / "config.json").read_text()


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", '{"db_path": 5}', '{"db_path": "  "}'])
def test_broken_config_falls_back_to_default(home: Path, content: str) -> None:
    (home / "config.json").write_text(content)
    assert config.load_db_path() == home / "finance.db"
    config.save_db_path(home.parent / "other.db")  # and can be overwritten
    assert config.load_db_path() == (home.parent / "other.db").resolve()


def test_attachments_folder_per_database(tmp_path: Path) -> None:
    assert attachments_dir_for(tmp_path / "finance.db") == tmp_path / "attachments"
    assert attachments_dir_for(tmp_path / "work.db") == tmp_path / "work_attachments"
    assert FinanceDB(tmp_path / "work.db").attachments_root == tmp_path / "work_attachments"


def test_check_existing_accepts_app_database(tmp_path: Path) -> None:
    path = tmp_path / "mine.db"
    FinanceDB(path).add_transaction(
        type="spent", objective="Coffee", amount="3.50", date_str="2026-12-01"
    )
    check_existing_database(path)


def test_check_existing_rejects_wrong_files(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not found"):
        check_existing_database(tmp_path / "missing.db")

    empty = tmp_path / "empty.db"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="not a Personal Stuff Manager database"):
        check_existing_database(empty)

    text = tmp_path / "notes.db"
    text.write_text("hello")
    with pytest.raises(ValueError, match="not a Personal Stuff Manager database"):
        check_existing_database(text)

    # Some other app's SQLite database: refused, and left untouched.
    other = tmp_path / "other.sqlite"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE songs (title TEXT)")
    conn.commit()
    conn.close()
    before = other.read_bytes()
    with pytest.raises(ValueError, match="not a Personal Stuff Manager database"):
        check_existing_database(other)
    assert other.read_bytes() == before


def test_check_existing_rejects_newer_schema(tmp_path: Path) -> None:
    path = tmp_path / "future.db"
    FinanceDB(path)
    conn = sqlite3.connect(path)
    conn.execute(f"PRAGMA user_version = {LATEST_VERSION + 1}")
    conn.close()
    with pytest.raises(SchemaTooNewError):
        check_existing_database(path)


def test_copy_to_moves_data_and_attachments(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "old" / "finance.db")
    db.add_transaction(type="received", objective="Salary", amount="1000", date_str="2026-12-01")
    contact_id = db.add_contact(kind="client", name="Ana")
    source = tmp_path / "contract.txt"
    source.write_text("signed")
    db.add_attachment(contact_id, source)
    db.set_password("secret1")

    dest = tmp_path / "new place" / "money.db"
    db.copy_to(dest)

    moved = FinanceDB(dest)
    assert moved.attachments_root == tmp_path / "new place" / "money_attachments"
    assert [t.objective for t in moved.list_transactions()] == ["Salary"]
    [attachment] = moved.list_attachments(contact_id)
    assert moved.attachment_path(attachment).read_text() == "signed"
    assert moved.check_password("secret1")
    # The original is untouched.
    assert [t.objective for t in db.list_transactions()] == ["Salary"]
    assert db.attachment_path(db.list_attachments(contact_id)[0]).exists()


def test_copy_to_never_overwrites(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "finance.db")
    existing = tmp_path / "taken.db"
    existing.write_text("keep me")
    with pytest.raises(ValueError, match="already exists"):
        db.copy_to(existing)
    assert existing.read_text() == "keep me"

    busy = tmp_path / "elsewhere" / "busy_attachments"
    busy.mkdir(parents=True)
    (busy / "file.txt").write_text("keep me too")
    with pytest.raises(ValueError, match="not empty"):
        db.copy_to(tmp_path / "elsewhere" / "busy.db")
    assert not (tmp_path / "elsewhere" / "busy.db").exists()
    assert (busy / "file.txt").read_text() == "keep me too"
