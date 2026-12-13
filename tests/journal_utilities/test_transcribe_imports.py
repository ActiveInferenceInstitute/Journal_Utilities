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
        ("TranscriptionService(None, 'cpu', 1, 'int8')", "whisperx"),
        ("asyncio.run(process_untranscribed_sessions(*([None] * 11)))", "surrealdb"),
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
        assert f"No module named '{missing}'" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
