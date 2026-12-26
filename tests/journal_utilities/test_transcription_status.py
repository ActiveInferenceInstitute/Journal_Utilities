"""Tests for scripts/transcription_status.py (no GPU, no network)."""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "src"))

import transcription_status


def _make_item(root: Path, rel: str, vid: str) -> None:
    item = root / transcription_status.SRC_PREFIX / rel
    item.mkdir(parents=True)
    meta = {
        "series": rel.split("/")[0],
        "item": rel.split("/")[-1],
        "parts": [{"video_id": vid}],
    }
    (item / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")


def _manifest(tmp_path: Path) -> Path:
    path = tmp_path / "channel_videos.json"
    path.write_text(json.dumps({"videos": []}), encoding="utf-8")
    return path


def test_main_report_unions_registries_and_sorts_private_ids(tmp_path, monkeypatch, capsys):
    journal = tmp_path / "journal"
    _make_item(journal, "A/legacy_private", "vidlegacy01")
    _make_item(journal, "A/runtime_private", "vidruntime1")
    legacy = journal / transcription_status.SRC_PREFIX / "private_videos.json"
    legacy.write_text(
        json.dumps({"videos": [{"video_id": "vidlegacy01"}]}), encoding="utf-8"
    )
    runtime = tmp_path / "private_videos.json"
    runtime.write_text(
        json.dumps({"private_video_ids": ["zzzzprivate", "aaprivate1", "vidruntime1"]}),
        encoding="utf-8",
    )
    monkeypatch.setenv("PRIVATE_VIDEOS_PATH", str(runtime))
    monkeypatch.setattr(transcription_status, "MANIFEST", _manifest(tmp_path))
    report = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["transcription_status.py", "--journal", str(journal), "--report", str(report)],
    )

    assert transcription_status.main() == 0

    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["private"] == [
        "aaprivate1",
        "vidlegacy01",
        "vidruntime1",
        "zzzzprivate",
    ]
    assert payload["missing"] == []
    assert payload["excluded"] == ["A/legacy_private", "A/runtime_private"]
    assert "registered private ids:    4" in capsys.readouterr().out


def test_main_report_without_private_ids(tmp_path, monkeypatch, capsys):
    journal = tmp_path / "journal"
    _make_item(journal, "A/public", "vidpublic01")
    monkeypatch.setenv("PRIVATE_VIDEOS_PATH", str(tmp_path / "missing.json"))
    monkeypatch.setattr(transcription_status, "MANIFEST", _manifest(tmp_path))
    report = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["transcription_status.py", "--journal", str(journal), "--report", str(report)],
    )

    assert transcription_status.main() == 0

    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["private"] == []
    assert payload["missing"] == ["A/public"]
    assert payload["excluded"] == []
    assert "registered private ids:    0" in capsys.readouterr().out
