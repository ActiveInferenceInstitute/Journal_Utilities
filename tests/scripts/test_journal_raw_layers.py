"""Raw-layer manifests for ActiveInferenceJournal."""

from __future__ import annotations

from pathlib import Path

from journal_utilities.release_assets import read_manifest, verify_rows
from scripts.journal_raw_layers import plan_journal, validate_journal


def _journal(tmp_path: Path) -> Path:
    journal = tmp_path / "Journal"
    item = journal / "data" / "video" / "source" / "Item_001"
    item.mkdir(parents=True)
    (item / "transcript.json").write_text("x" * (1024 * 1024 + 1), encoding="utf-8")
    (item / "small_transcript.json").write_text("{}", encoding="utf-8")
    (item / "captions").mkdir()
    (item / "captions" / "en.srt").write_text("1\n00:00 --> 00:01\nhi\n", encoding="utf-8")
    (item / "assets" / "csv").mkdir(parents=True)
    (item / "assets" / "csv" / "tokens.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    return journal


def test_plan_maps_layers_to_bundles(tmp_path: Path) -> None:
    journal = _journal(tmp_path)

    plan = plan_journal(journal, tag="raw-layers-1", staging_dir=tmp_path / "stage")

    assert sorted({row.layer for row in plan.rows}) == ["assets-csv", "captions", "transcripts"]
    assert len(plan.rows) == 3  # the small transcript.json stays out of the release
    assert plan.release_manifest is not None and plan.layer_manifest is not None
    assert {row.asset for row in plan.assets} == {
        "raw-layers-1-assets-csv.tar.gz",
        "raw-layers-1-captions.tar.gz",
        "raw-layers-1-transcripts.tar.gz",
    }

    layer_manifest = read_manifest(plan.layer_manifest, layers=True)
    assert {row.layer: row.asset for row in layer_manifest} == {
        "assets-csv": "raw-layers-1-assets-csv.tar.gz",
        "captions": "raw-layers-1-captions.tar.gz",
        "transcripts": "raw-layers-1-transcripts.tar.gz",
    }
    assert verify_rows(journal, layer_manifest).ok


def test_validate_reports_missing_and_mismatched_files_with_a_fetch_hint(tmp_path: Path) -> None:
    journal = _journal(tmp_path)
    plan_journal(journal, tag="raw-layers-1", staging_dir=tmp_path / "stage")
    assert validate_journal(journal, tag="raw-layers-1").ok

    item = journal / "data" / "video" / "source" / "Item_001"
    (item / "captions" / "en.srt").unlink()
    (item / "transcript.json").write_text("changed", encoding="utf-8")

    report = validate_journal(journal, tag="raw-layers-1")

    assert not report.ok
    assert [row.path for row in report.missing] == [
        "data/video/source/Item_001/captions/en.srt"
    ]
    assert [row.path for row, _ in report.mismatched] == [
        "data/video/source/Item_001/transcript.json"
    ]


def test_dry_run_does_not_write_journal_manifests(tmp_path: Path) -> None:
    journal = _journal(tmp_path)

    plan = plan_journal(journal, tag="raw-layers-1", write=False)

    assert len(plan.rows) == 3
    assert plan.assets == []
    assert not (journal / "data" / "raw-layers-1.tsv").exists()
    assert not (journal / ".release-staging").exists()
