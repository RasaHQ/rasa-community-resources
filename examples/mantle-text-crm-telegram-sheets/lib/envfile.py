"""A small .env reader and writer. Values are literal, to the end of the line.

Variables already in the environment win, so a secret manager can supply them
and nothing needs to be written to disk.
"""

from __future__ import annotations

import os
from pathlib import Path


def read(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    pairs = (
        line.split("=", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    )
    return {name.strip(): value for name, value in pairs if value}


def merged(path: Path, environ=None) -> dict[str, str]:
    environ = os.environ if environ is None else environ
    return {**read(path), **{k: v for k, v in environ.items() if v}}


def store(path: Path, name: str, value: str) -> None:
    """Set one line, keeping the rest. The file is readable by its owner only."""
    if "\n" in value or "\r" in value:
        raise ValueError("a value must be one line")
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    kept = [line for line in lines if line.split("=", 1)[0].strip() != name]
    temporary = path.with_name(path.name + ".new")
    temporary.unlink(missing_ok=True)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write("\n".join([*kept, f"{name}={value}"]) + "\n")
    temporary.replace(path)
