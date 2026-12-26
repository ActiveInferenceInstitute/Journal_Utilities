"""Regression tests: enrich_metadata writes private registry to runtime state."""

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "src"))


def _load_enrich_metadata():
    spec = importlib.util.spec_from_file_location(
        "enrich_metadata", REPO / "scripts" / "enrich_metadata.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


enrich = _load_enrich_metadata()


def test_write_private_registry_uses_runtime_path_not_public_journal(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime" / "private_videos.json"
    monkeypatch.setenv("PRIVATE_VIDEOS_PATH", str(runtime))
    journal = tmp_path / "journal"
    (journal / enrich.SRC_PREFIX).mkdir(parents=True)
    report = {"private_registry": {}}
    db_records = {
        "vidprivate1": {"is_private": True, "title": "Private talk"},
        "vidpublic001": {"is_private": False, "title": "Public talk"},
    }

    enrich.write_private_registry(journal, db_records, {}, True, report)

    assert runtime.exists()
    assert not (journal / enrich.SRC_PREFIX / "private_videos.json").exists()
    data = json.loads(runtime.read_text(encoding="utf-8"))
    assert data["private_video_ids"] == ["vidprivate1"]
    assert data["videos"] == [{"video_id": "vidprivate1", "title": "Private talk"}]
    assert report["private_registry"] == {"videos": 1, "written": True}


def test_write_private_registry_merges_existing_ids_and_dry_run_is_read_only(
    tmp_path, monkeypatch
):
    runtime = tmp_path / "private_videos.json"
    monkeypatch.setenv("PRIVATE_VIDEOS_PATH", str(runtime))
    runtime.write_text(
        json.dumps(
            {
                "private_video_ids": ["alreadyhere1"],
                "videos": [{"video_id": "alreadyhere1", "title": "Older"}],
            }
        ),
        encoding="utf-8",
    )
    journal = tmp_path / "journal"
    db_records = {"vidprivate1": {"is_private": True, "title": "Private talk"}}

    dry_report = {"private_registry": {}}
    enrich.write_private_registry(journal, db_records, {}, False, dry_report)
    assert dry_report["private_registry"] == {"videos": 1, "written": False}
    assert json.loads(runtime.read_text(encoding="utf-8"))["private_video_ids"] == [
        "alreadyhere1"
    ]

    apply_report = {"private_registry": {}}
    enrich.write_private_registry(journal, db_records, {}, True, apply_report)
    data = json.loads(runtime.read_text(encoding="utf-8"))
    assert data["private_video_ids"] == ["alreadyhere1", "vidprivate1"]
    assert [entry["video_id"] for entry in data["videos"]] == [
        "alreadyhere1",
        "vidprivate1",
    ]
