"""Smoke tests for contacts and document attachments."""

from pathlib import Path

from app.database import FinanceDB


def test_contacts_and_attachments(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    contact_id = db.add_contact(
        kind="client",
        name="Ada Client",
        email="ada@example.com",
        phone="+1 555 0100",
        linkedin="https://linkedin.com/in/ada",
        discord="ada#1234",
        telegram="@ada",
        other="Slack: @ada",
        notes="Prefers email",
        address="12 Market St",
    )

    collab_id = db.add_contact(
        kind="collaborator",
        name="Ben Collab",
        email="ben@example.com",
    )

    clients = db.list_contacts(kind="client")
    assert len(clients) == 1
    assert clients[0].name == "Ada Client"

    found = db.list_contacts(query="@ada")
    assert [c.id for c in found] == [contact_id]

    db.update_contact(
        contact_id,
        kind="client",
        name="Ada Client",
        email="ada@new.example.com",
        phone="+1 555 0100",
        linkedin="https://linkedin.com/in/ada",
        discord="ada#1234",
        telegram="@ada",
        other="Slack: @ada",
        notes="Updated",
        address="12 Market St",
    )
    updated = db.get_contact(contact_id)
    assert updated is not None
    assert updated.email == "ada@new.example.com"
    assert updated.notes == "Updated"

    source = tmp_path / "contract.txt"
    source.write_text("hello contract", encoding="utf-8")
    att_id = db.add_attachment(contact_id, source)
    attachments = db.list_attachments(contact_id)
    assert len(attachments) == 1
    assert attachments[0].original_name == "contract.txt"
    path = db.attachment_path(attachments[0])
    assert path.exists()
    assert path.read_text(encoding="utf-8") == "hello contract"

    db.delete_attachment(att_id)
    assert db.list_attachments(contact_id) == []
    assert not path.exists()

    counts = db.contact_counts()
    assert counts["all"] == 2
    assert counts["client"] == 1
    assert counts["collaborator"] == 1

    db.delete_contact(contact_id)
    assert db.get_contact(contact_id) is None
    assert db.get_contact(collab_id) is not None


def test_failed_attachment_copy_leaves_no_files(tmp_path: Path) -> None:
    import shutil

    db = FinanceDB(tmp_path / "test.db")
    contact_id = db.add_contact(kind="client", name="Ada")
    source = tmp_path / "big.pdf"
    source.write_bytes(b"x" * 100)

    real_copy2 = shutil.copy2

    def failing_copy2(src, dst, *args, **kwargs):
        Path(dst).write_bytes(b"partial")
        raise OSError(28, "No space left on device")

    shutil.copy2 = failing_copy2
    try:
        try:
            db.add_attachment(contact_id, source)
        except OSError:
            pass
        else:
            raise AssertionError("expected OSError")
    finally:
        shutil.copy2 = real_copy2

    assert db.list_attachments(contact_id) == []
    assert list((db.attachments_root / str(contact_id)).iterdir()) == []


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        test_contacts_and_attachments(Path(tmp))
    with TemporaryDirectory() as tmp:
        test_failed_attachment_copy_leaves_no_files(Path(tmp))
    print("ok")
