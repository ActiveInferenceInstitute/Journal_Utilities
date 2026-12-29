"""Atomic writer guarantees for canonical state and paired artifacts."""

from pathlib import Path

import pytest

from journal_utilities.utils import atomic


def test_atomic_write_text_replaces_content(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "state.json"
    atomic.atomic_write_text(path, '{"a": 1}\n')
    atomic.atomic_write_text(path, '{"a": 2}\n')

    assert path.read_text(encoding="utf-8") == '{"a": 2}\n'
    assert not list(path.parent.glob("*.tmp"))


def test_atomic_write_texts_stages_both_before_publishing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text_path = tmp_path / "transcript.txt"
    json_path = tmp_path / "transcript.json"
    text_path.write_text("old text", encoding="utf-8")
    json_path.write_text("old json", encoding="utf-8")

    real_stage = atomic._stage_text
    calls = {"count": 0}

    def flaky_stage(path: Path, content: str, encoding: str) -> Path:
        calls["count"] += 1
        if calls["count"] == 2:
            raise OSError("disk full")
        return real_stage(path, content, encoding)

    monkeypatch.setattr(atomic, "_stage_text", flaky_stage)
    with pytest.raises(OSError, match="disk full"):
        atomic.atomic_write_texts([(text_path, "new text"), (json_path, "new json")])

    assert text_path.read_text(encoding="utf-8") == "old text"
    assert json_path.read_text(encoding="utf-8") == "old json"
    assert not list(tmp_path.glob("*.tmp"))


def test_failed_rollback_retains_the_original_and_reports_its_path(tmp_path, monkeypatch):
    first, second = tmp_path / "first.json", tmp_path / "second.txt"
    first.write_bytes(b"previous json\n")
    second.write_bytes(b"previous text\n")
    replace = atomic.os.replace

    def refuse_second_and_rollback(src, dst):
        if dst == second or src.suffix == ".bak":
            raise PermissionError("rename refused")
        replace(src, dst)

    monkeypatch.setattr(atomic.os, "replace", refuse_second_and_rollback)
    with pytest.raises(OSError, match="Rollback failed") as raised:
        atomic.atomic_write_texts([(first, "new json"), (second, "new text")])

    (backup,) = set(tmp_path.iterdir()) - {first, second}
    assert str(backup) in str(raised.value)
    assert backup.read_bytes() == b"previous json\n"
    assert second.read_bytes() == b"previous text\n"


def test_backup_failure_does_not_publish_or_leave_staging_files(tmp_path, monkeypatch):
    first, second = tmp_path / "first.json", tmp_path / "second.txt"
    first.write_bytes(b"previous")

    def refuse_link(*args, **kwargs):
        raise OSError("hard links unsupported")

    monkeypatch.setattr(atomic.os, "link", refuse_link)
    with pytest.raises(OSError, match="hard links unsupported"):
        atomic.atomic_write_texts([(first, "replacement"), (second, "text")])
    assert list(tmp_path.iterdir()) == [first]
    assert first.read_bytes() == b"previous"
