"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import tempfile


@contextmanager
def _queue_lock(queue_path: Path):
    lock_path = queue_path.parent / "queue.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_file = open(lock_path, "a+", encoding="utf-8")
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        finally:
            lock_file.close()


def _atomic_write_lines(queue_path: Path, lines: list[str]) -> None:
    payload = ("\n".join(lines) + "\n") if lines else ""
    fd, tmp_name = tempfile.mkstemp(prefix=".queue-", suffix=".tmp", dir=str(queue_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(payload)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, queue_path)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        finally:
            raise


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number.

    The ticket number is how many names are in the file after this join.
    Strip spaces around the name before storing it.
    Raise ValueError, and do not create or change the file, when the
    stripped name is empty, longer than 40 characters, or the original
    name contains a newline.
    """
    if "\n" in name or "\r" in name:
        raise ValueError("name must not contain newlines")

    cleaned = name.strip()
    if not cleaned or len(cleaned) > 40:
        raise ValueError("invalid name length")

    queue_path = Path(path)
    with _queue_lock(queue_path):
        existing: list[str] = []
        if queue_path.exists():
            content = queue_path.read_text(encoding="utf-8")
            existing = [line for line in content.splitlines() if line != ""]

        existing.append(cleaned)
        _atomic_write_lines(queue_path, existing)
        return len(existing)


def take(path: str | Path) -> str:
    """Remove and return the first name.

    Raise LookupError when the file is missing or has no names.
    """
    queue_path = Path(path)
    with _queue_lock(queue_path):
        if not queue_path.exists():
            raise LookupError("queue file does not exist")

        content = queue_path.read_text(encoding="utf-8")
        lines = [line for line in content.splitlines() if line != ""]
        if not lines:
            raise LookupError("queue is empty")

        first = lines[0]
        remaining = lines[1:]
        _atomic_write_lines(queue_path, remaining)
        return first
