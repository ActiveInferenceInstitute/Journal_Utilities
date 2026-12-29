"""Offline channel downloader CLI behavior."""

import json
import logging
import subprocess
import sys
from pathlib import Path


def test_log_follows_output_dir_outside_repository(tmp_path):
    script = Path(__file__).resolve().parents[2] / "scripts/download_channel.py"
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"channel_id": "test", "videos": []}))
    output = tmp_path / "custom" / "output"
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            "--manifest",
            str(manifest),
            "--output-dir",
            str(output),
            "--transcripts",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert "DOWNLOAD COMPLETE" in (output / "download.log").read_text(encoding="utf-8")
    assert (output / "download_manifest.json").is_file()
    assert not (tmp_path / "data").exists()


def test_embedded_runs_do_not_reuse_or_replace_the_callers_handlers(tmp_path):
    from scripts.download_channel import main

    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"videos": []}')
    root = logging.getLogger()
    before = root.handlers.copy(), root.level
    for name in ("first", "second"):
        output = tmp_path / name
        assert (
            main(["--manifest", str(manifest), "--output-dir", str(output), "--transcripts"]) == 0
        )
        assert (root.handlers, root.level) == before
    for name in ("first", "second"):
        assert (tmp_path / name / "download.log").read_text().count("DOWNLOAD COMPLETE") == 1
