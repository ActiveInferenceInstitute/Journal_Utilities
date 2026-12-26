"""Atomic file writes for canonical manifests and generated state.

A temporary file in the destination directory is flushed and fsynced before
``os.replace`` publishes it, so an interrupted write never truncates the
previous canonical file. ``atomic_write_texts`` stages a set of files (for
example a transcript TXT/JSON pair) before replacing any destination.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from pathlib import Path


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
    """Stage every (path, content) pair, then replace destinations together."""
    staged: list[tuple[Path, Path]] = []
    try:
        for path, content in items:
            staged.append((Path(path), _stage_text(Path(path), content, encoding)))
        for path, tmp_path in staged:
            os.replace(tmp_path, path)
            _fsync_dir(path.parent)
    except BaseException:
        for _, tmp_path in staged:
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
