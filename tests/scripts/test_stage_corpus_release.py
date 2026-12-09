"""Selection and manifest tests for ``stage_corpus_release.py``."""

from __future__ import annotations

from pathlib import Path

import pytest

from journal_utilities.release_assets import extract_bundle, read_manifest, verify_rows
from scripts.stage_corpus_release import (
    full_json_paths,
    is_full_json,
    plan_corpus,
)


def _output(root: Path) -> Path:
    output = root / "data" / "output"
    output.mkdir(parents=True)
    return output


def _write(path: Path, text: str = "{}\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("data/output/abcdefghijk.json", True),
        ("data/output/abcdefghijk_sess01.json", True),
        ("data/output/youtube_abcdefghijk.json", True),
        ("data/output/ActInf GuestStream [abcdefghijk].json", True),
        ("data/output/transcripts/abcdefghijk.json", True),
        ("data/output/abcdefghijk.simple.json", False),
        ("data/output/channel_videos.json", False),
        ("data/output/download_manifest.json", False),
        ("data/output/youtube-weekly/abcdefghijk.json", False),
        ("data/output/transcripts/abcdefghijk.txt", False),
    ],
)
def test_is_full_json_classifies_output_files(path: str, expected: bool) -> None:
    assert is_full_json(path) is expected


def test_full_json_paths_ignores_simple_and_state_files(tmp_path: Path) -> None:
    output = _output(tmp_path)
    _write(output / "abcdefghijk.json")
    _write(output / "youtube_abcdefghijk.json")
    _write(output / "transcripts" / "abcdefghijk.json")
    _write(output / "abcdefghijk.simple.json")
    _write(output / "abcdefghijk.simple.txt")
    _write(output / "channel_videos.json")
    _write(output / "youtube-weekly" / "abcdefghijk.json")

    assert [path.name for path in full_json_paths(tmp_path)] == [
        "abcdefghijk.json",
        "abcdefghijk.json",
        "youtube_abcdefghijk.json",
    ]


def test_plan_writes_manifest_inventory_and_round_trips(tmp_path: Path) -> None:
    output = _output(tmp_path)
    _write(output / "abcdefghijk.json", '{"a": 1}\n')
    _write(output / "transcripts" / "lmnopqrstuv.json", '{"b": 2}\n')
    _write(output / "abcdefghijk.simple.json")

    plan = plan_corpus(tmp_path, date="2026-12", scope="all")

    assert plan.tag == "corpus-full-json-2026-12"
    assert len(plan.rows) == 2
    assert plan.assets and plan.assets[0].asset == plan.rows[0].asset
    assert plan.manifest_path is not None and plan.inventory_path is not None
    assert plan.manifest_path.name == "release-manifest-2026-12.tsv"
    assert plan.inventory_path.name == "release-inventory-2026-12.tsv"

    manifest = read_manifest(plan.manifest_path)
    inventory = read_manifest(plan.inventory_path)
    assert {row.asset for row in manifest} == {row.asset for row in inventory}
    assert {row.path for row in inventory} == {
        "data/output/abcdefghijk.json",
        "data/output/transcripts/lmnopqrstuv.json",
    }
    assert verify_rows(tmp_path, inventory).ok

    restored = tmp_path / "restored"
    extract_bundle(
        plan.staging_dir / manifest[0].asset,
        restored,
        inventory,
        dest_root=manifest[0].path,
    )
    assert (restored / "data/output/abcdefghijk.json").is_file()


def test_new_scope_skips_files_already_in_an_inventory(tmp_path: Path) -> None:
    output = _output(tmp_path)
    _write(output / "abcdefghijk.json")
    _write(output / "lmnopqrstuv.json")
    plan_corpus(tmp_path, date="2026-12", scope="all")

    follow_up = plan_corpus(tmp_path, date="2026-12-15", scope="new")

    assert follow_up.rows == []


def test_large_batches_split_into_parts_under_the_asset_limit(tmp_path: Path) -> None:
    output = _output(tmp_path)
    for index in range(3):
        _write(output / f"abcdefghij{index}.json", f'{{"i": {index}}}\n')

    plan = plan_corpus(tmp_path, date="2027-01", scope="all", max_members=2)

    assert [row.asset for row in plan.assets] == [
        "corpus-full-json-2027-01-part1.tar.gz",
        "corpus-full-json-2027-01-part2.tar.gz",
    ]
    assert len(plan.rows) == 3
    assert read_manifest(plan.manifest_path) == plan.assets


def test_dry_run_does_not_write_manifests(tmp_path: Path) -> None:
    output = _output(tmp_path)
    _write(output / "abcdefghijk.json")

    plan = plan_corpus(tmp_path, date="2027-02", scope="all", write=False)

    assert plan.rows and plan.assets == []
    assert not (output / "release-manifest-2027-02.tsv").exists()


def test_bad_date_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="YYYY-MM"):
        plan_corpus(tmp_path, date="December", scope="all")


def test_new_scope_includes_a_changed_file(tmp_path: Path) -> None:
    output = _output(tmp_path)
    target = _write(output / "abcdefghijk.json", '{"v": 1}\n')
    original = plan_corpus(tmp_path, date="2026-12", scope="all").rows[0].sha256

    target.write_text('{"v": 2}\n', encoding="utf-8")
    follow_up = plan_corpus(tmp_path, date="2026-12-15", scope="new")

    assert [row.path for row in follow_up.rows] == ["data/output/abcdefghijk.json"]
    assert follow_up.rows[0].sha256 != original
