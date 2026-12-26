"""Guard tests for the Makefile non-loopback database credential guard."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = ROOT / "Makefile"


def _run_db_start(tmp_path: Path, *, bind: str, password: str, user: str = "root"):
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir(exist_ok=True)
    stub = stub_dir / "surreal"
    if not stub.exists():
        stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        stub.chmod(0o755)
    env = {**os.environ, "PATH": f"{stub_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
    return subprocess.run(
        [
            "make",
            "-f",
            str(MAKEFILE),
            "db-start",
            f"DB_BIND={bind}",
            f"DB_PASS={password}",
            f"DB_USER={user}",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )


@pytest.mark.parametrize("password", ["", "   ", "\t", "root", " root ", "ROOT"])
def test_non_loopback_rejects_empty_whitespace_or_root_password(tmp_path, password):
    result = _run_db_start(tmp_path, bind="0.0.0.0:8080", password=password)
    assert result.returncode != 0
    assert "Refusing non-loopback bind" in result.stdout + result.stderr


@pytest.mark.parametrize(
    ("bind", "password"),
    [
        ("0.0.0.0:8080", "correct-horse-battery-staple"),
        ("127.0.0.1:8080", "root"),
        ("localhost:8080", ""),
    ],
)
def test_loopback_or_strong_password_allows_start(tmp_path, bind, password):
    result = _run_db_start(tmp_path, bind=bind, password=password)
    assert result.returncode == 0, result.stdout + result.stderr
