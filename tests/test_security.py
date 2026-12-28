"""Tests for the app password (lock screen)."""

from pathlib import Path

from app.database import FinanceDB
from app.security import hash_password, validate_new_password, verify_password


def _raises(fn, message: str) -> None:
    try:
        fn()
    except ValueError as exc:
        assert message in str(exc), exc
    else:
        raise AssertionError(f"expected ValueError containing {message!r}")


def test_hash_and_verify() -> None:
    stored = hash_password("correct horse")
    assert stored.startswith("scrypt$32768$8$1$")
    assert verify_password("correct horse", stored)
    assert not verify_password("correct hors", stored)
    assert not verify_password("", stored)
    # Salted: same password, different hash.
    assert hash_password("correct horse") != stored
    # Unicode and surrounding spaces are significant, not stripped.
    uni = hash_password(" pässwörd ")
    assert verify_password(" pässwörd ", uni)
    assert not verify_password("pässwörd", uni)


def test_malformed_hash_never_verifies() -> None:
    for bad in ("", "plain", "md5$1$2$3$aa$bb", "scrypt$x$8$1$aa$bb", "scrypt$16384$8$1$zz$bb"):
        assert not verify_password("anything", bad)


def test_validate_new_password() -> None:
    validate_new_password("abcd")
    _raises(lambda: validate_new_password("abc"), "at least 4")
    _raises(lambda: validate_new_password("    "), "only spaces")


def test_set_change_remove_password(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    assert not db.has_password()
    assert db.check_password("")  # nothing set: always unlocked

    db.set_password("first-pass")
    assert db.has_password()
    assert db.check_password("first-pass")
    assert not db.check_password("wrong")

    # Changing requires the current password.
    _raises(lambda: db.set_password("second-pass"), "current password is incorrect")
    _raises(lambda: db.set_password("second-pass", current_password="wrong"), "incorrect")
    _raises(lambda: db.set_password("abc", current_password="first-pass"), "at least 4")
    assert db.check_password("first-pass")  # failed changes left it alone

    db.set_password("second-pass", current_password="first-pass")
    assert db.check_password("second-pass")
    assert not db.check_password("first-pass")

    # Survives reopening.
    assert FinanceDB(tmp_path / "test.db").check_password("second-pass")

    _raises(lambda: db.remove_password("wrong"), "incorrect")
    db.remove_password("second-pass")
    assert not db.has_password()
    _raises(lambda: db.remove_password("second-pass"), "no password is set")

    # Can be set again from scratch after removal.
    db.set_password("third-pass")
    assert db.check_password("third-pass")


def test_password_is_not_stored_in_plain_text(tmp_path: Path) -> None:
    db = FinanceDB(tmp_path / "test.db")
    db.set_password("hunter2-secret")
    assert b"hunter2-secret" not in (tmp_path / "test.db").read_bytes()


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    test_hash_and_verify()
    test_malformed_hash_never_verifies()
    test_validate_new_password()
    for test in (test_set_change_remove_password, test_password_is_not_stored_in_plain_text):
        with TemporaryDirectory() as tmp:
            test(Path(tmp))
    print("ok")
