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
