"""Atomic file writes for canonical manifests and generated state.

A temporary file in the destination directory is flushed and fsynced before
``os.replace`` publishes it, so an interrupted write never truncates the
previous canonical file. ``atomic_write_texts`` stages a set of files (for
example a transcript TXT/JSON pair) before replacing any destination.
"""

from __future__ import annotations

import os
import stat
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path


class AtomicRollbackError(OSError):
    """An earlier replacement could not be undone. Stop writing until recovery."""


def _fsync_dir(directory: Path) -> None:
    """Best-effort directory fsync so the rename itself is durable."""
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _stage_text(path: Path, content: str, encoding: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content.encode(encoding))
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    return tmp_path


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write *content* to *path* via temp + fsync + atomic replace."""
    path = Path(path)
    tmp_path = _stage_text(path, content, encoding)
    try:
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    _fsync_dir(path.parent)


def atomic_write_texts(items: Sequence[tuple[Path, str]], encoding: str = "utf-8") -> None:
    """Stage all files and roll back earlier replacements on a publication error.

    Each rename is atomic. A group of renames cannot be atomic across a crash
    or concurrent writers. Keep a same-directory link to each prior file until
    all replacements succeed so rollback restores its exact bytes and mode.
    """
    staged: list[tuple[Path, Path]] = []
    originals: dict[Path, Path | None] = {}
    published: list[Path] = []
    try:
        for path, content in items:
            path = Path(path)
            if path in originals:
                raise ValueError(f"Duplicate output path: {path}")
            tmp_path = _stage_text(path, content, encoding)
            staged.append((path, tmp_path))
            try:
                mode = path.lstat().st_mode
            except FileNotFoundError:
                originals[path] = None
            else:
                if not stat.S_ISREG(mode):
                    raise ValueError(f"Refusing to replace a non-regular file: {path}")
                backup = tmp_path.with_suffix(".bak")
                os.link(path, backup, follow_symlinks=False)
                originals[path] = backup
        for path, tmp_path in staged:
            os.replace(tmp_path, path)
            published.append(path)
            _fsync_dir(path.parent)
    except BaseException as exc:
        recovery_errors = []
        for path in reversed(published):
            # On rollback failure the backup must survive cleanup for recovery.
            original = originals.pop(path)
            try:
                if original is None:
                    path.unlink(missing_ok=True)
                else:
                    os.replace(original, path)
                _fsync_dir(path.parent)
            except OSError as error:
                recovery_errors.append(f"{path} (backup: {original}): {error}")
        if recovery_errors:
            raise AtomicRollbackError("Rollback failed for " + ", ".join(recovery_errors)) from exc
        raise
    finally:
        for _, tmp_path in staged:
            with suppress(OSError):
                tmp_path.unlink()
        for original in originals.values():
            if original is not None:
                with suppress(OSError):
                    original.unlink()
