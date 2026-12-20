"""Exercise optional service boundaries with Python's site packages disabled."""

import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"

PRELUDE = """
import asyncio
import sys
sys.path.insert(0, sys.argv[1])
from journal_utilities.transcribe.transcribe import (
    TranscriptionService, process_untranscribed_sessions,
)
"""


@pytest.mark.parametrize(
    ("operation", "missing"),
    [
        ("", ""),
        (
            "TranscriptionService(None, 'cpu', 1, 'int8')",
            "No module named 'torch'"
            if sys.version_info < (3, 15)
            else "Speaker transcription requires the transcribe extra on Python 3.12–3.14",
        ),
        (
            "asyncio.run(process_untranscribed_sessions(*([None] * 11)))",
            "No module named 'surrealdb'",
        ),
    ],
)
def test_optional_dependencies_are_loaded_only_on_use(operation: str, missing: str) -> None:
    """Module import needs neither extra. DB sessions must fail before loading models."""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", PRELUDE + operation, str(SRC)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    if missing:
        assert result.returncode != 0
        assert missing in result.stderr
    else:
        assert result.returncode == 0, result.stderr


def _run_local(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run without any site packages. Even a failing limit cannot start inference."""
    audio = tmp_path / "audio"
    audio.mkdir()
    for name in ("c", "a", "b"):
        (audio / f"{name}.wav").touch()
    return subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            str(SRC.parent / "scripts" / "transcribe_missing.py"),
            "--audio-dir",
            str(audio),
            "--transcript-dir",
            str(tmp_path / "texts"),
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_local_limit_follows_cache_filter_and_sort(tmp_path: Path) -> None:
    """Preview and execution select the same first missing item."""
    texts = tmp_path / "texts"
    texts.mkdir()
    (texts / "a.txt").write_text("cached", encoding="utf-8")
    result = _run_local(tmp_path, "--dry-run", "--max-files", "1")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "b  (b.wav)"
    assert list(texts.iterdir()) == [texts / "a.txt"]


@pytest.mark.parametrize(("limit", "code"), [("0", 0), ("-1", 2)])
def test_local_limit_does_no_work(tmp_path: Path, limit: str, code: int) -> None:
    result = _run_local(tmp_path, "--max-files", limit)
    assert result.returncode == code, result.stderr
    assert not (tmp_path / "texts").exists()
    assert "Transcribing " not in result.stderr


def test_local_missing_backend_reports_profile(tmp_path: Path) -> None:
    result = _run_local(tmp_path, "--max-files", "1")
    assert result.returncode == 1, result.stderr
    assert "Transcribing a.wav" in result.stderr
    assert "Transcribing b.wav" not in result.stderr
    assert "transcribe-local" in result.stderr
    assert "pip install" not in result.stderr


def test_batch_api_rejects_negative_limit(tmp_path: Path) -> None:
    from journal_utilities.transcribe.transcriber import transcribe_missing

    with pytest.raises(ValueError, match="max_files"):
        transcribe_missing(tmp_path, tmp_path / "texts", max_files=-1)
