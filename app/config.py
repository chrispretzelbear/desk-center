"""Remembers which database file the app opens (``config.json``).

The config file always lives in the default data folder, so the app can find
it before it knows where the database is. With no config (or a broken one)
the app uses the default database location.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from app.database import default_data_dir, default_db_path


def config_file() -> Path:
    return default_data_dir() / "config.json"


def _same_file(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def is_default_db_path(path: Path) -> bool:
    return _same_file(Path(path), default_db_path())


def _read() -> dict:
    try:
        data = json.loads(config_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_db_path() -> Path:
    """The database the user picked, or the default location."""
    value: Optional[str] = _read().get("db_path")
    if isinstance(value, str) and value.strip():
        return Path(value)
    return default_db_path()


def save_db_path(path: Path) -> None:
    """Remember `path` for the next start (the default location is not stored)."""
    data = _read()
    if is_default_db_path(path):
        data.pop("db_path", None)
    else:
        data["db_path"] = str(Path(path).resolve())
    target = config_file()
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, target)  # atomic: never leaves a half-written config
