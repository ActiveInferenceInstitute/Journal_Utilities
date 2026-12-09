"""Bundle/manifest round-trips for the release-hosted corpora."""

from __future__ import annotations

import hashlib
import tarfile
from pathlib import Path

import pytest

from journal_utilities.release_assets import (
    ManifestRow,
    VerificationReport,
    build_bundle,
    extract_bundle,
    fetch_release,
    member_name,
    missing_release_inputs,
    read_manifest,
    sha256_file,
    verify_rows,
    write_manifest,
)


def _row(root: Path, path: str, asset: str = "bundle.tar.gz") -> ManifestRow:
    target = root / path
    return ManifestRow(
        asset=asset,
        size=target.stat().st_size,
        sha256=sha256_file(target),
        path=path,
    )


def _tree(root: Path) -> list[ManifestRow]:
    output = root / "data" / "output"
    output.mkdir(parents=True)
    (output / "a.json").write_text('{"a": 1}\n', encoding="utf-8")
    transcripts = output / "transcripts"
    transcripts.mkdir()
    (transcripts / "b.json").write_text('[{"text": "b"}]\n', encoding="utf-8")
    return [_row(root, "data/output/a.json"), _row(root, "data/output/transcripts/b.json")]


def test_bundle_is_deterministic_and_round_trips(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    rows = _tree(root)

    first = build_bundle(root, rows, dest_root="data/output", output=tmp_path / "one.tar.gz")
    second = build_bundle(root, rows, dest_root="data/output", output=tmp_path / "two.tar.gz")

    assert first.sha256 == second.sha256
    assert (tmp_path / "one.tar.gz").read_bytes() == (tmp_path / "two.tar.gz").read_bytes()
    assert first.path == "data/output"

    restore = tmp_path / "restore"
    assert extract_bundle(
        tmp_path / "one.tar.gz", restore, rows, dest_root="data/output"
    ) == len(rows)
    assert (restore / "data/output/a.json").read_text(encoding="utf-8") == '{"a": 1}\n'
    assert verify_rows(restore, rows).ok


def test_bundle_members_are_relative_to_the_destination_root(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    rows = _tree(root)
    build_bundle(root, rows, dest_root="data/output", output=tmp_path / "bundle.tar.gz")

    with tarfile.open(tmp_path / "bundle.tar.gz", "r:gz") as archive:
        assert [member.name for member in archive] == ["a.json", "transcripts/b.json"]


def test_verify_reports_missing_and_mismatched_files(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    rows = _tree(root)
    (root / "data/output/a.json").unlink()
    (root / "data/output/transcripts/b.json").write_text("tampered\n", encoding="utf-8")

    report = verify_rows(root, rows)

    assert not report.ok
    assert [row.path for row in report.missing] == ["data/output/a.json"]
    assert [row.path for row, _ in report.mismatched] == ["data/output/transcripts/b.json"]
    assert "missing" in report.summary()
    assert "scripts/fetch_release_assets.sh" in report.summary(
        fetch_hint="scripts/fetch_release_assets.sh corpus"
    )


@pytest.mark.parametrize(
    ("dest_root", "path", "expected"),
    [
        ("data/output", "data/output/foo.json", "foo.json"),
        (".", "data/video/item/transcript.json", "data/video/item/transcript.json"),
    ],
)
def test_member_name(dest_root: str, path: str, expected: str) -> None:
    assert member_name(dest_root, path) == expected


def test_member_name_rejects_paths_outside_the_destination_root() -> None:
    with pytest.raises(ValueError, match="outside destination root"):
        member_name("data/output", "data/export/foo.json")


def test_manifest_round_trip_with_layers(tmp_path: Path) -> None:
    rows = [
        ManifestRow("a.tar.gz", 3, "0" * 64, "data/output/a.json", "transcripts"),
        ManifestRow("b.tar.gz", 4, "1" * 64, "data/output/b.json", "captions"),
    ]
    path = tmp_path / "raw-layers.tsv"
    write_manifest(path, rows, layers=True)

    loaded = read_manifest(path, layers=True)
    assert [(row.layer, row.asset, row.path) for row in loaded] == [
        ("captions", "b.tar.gz", "data/output/b.json"),
        ("transcripts", "a.tar.gz", "data/output/a.json"),
    ]


def test_manifest_rejects_an_unknown_header(tmp_path: Path) -> None:
    path = tmp_path / "bad.tsv"
    path.write_text("name\tsize\nx\t1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="header"):
        read_manifest(path)


def test_fetch_restores_from_a_local_release_and_verifies(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    rows = _tree(repo)
    bundle = build_bundle(
        repo, rows, dest_root="data/output", output=tmp_path / "remote/tag/bundle.tar.gz"
    )
    release_manifest = tmp_path / "release-manifest.tsv"
    inventory = tmp_path / "inventory.tsv"
    write_manifest(release_manifest, [bundle])
    write_manifest(inventory, rows)
    for row in rows:
        (repo / row.path).unlink()

    report = fetch_release(
        root=repo,
        release_manifest=release_manifest,
        inventory=inventory,
        tag="tag",
        release_base=str(tmp_path / "remote"),
    )

    assert report.ok
    assert report.present == len(rows)
    assert (repo / "data/output/a.json").read_text(encoding="utf-8") == '{"a": 1}\n'
    assert verify_rows(repo, rows).ok
    assert not (repo / "data/output/.release-cache/tag/bundle.tar.gz").exists()


def test_fetch_pattern_restores_only_matching_members(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    rows = _tree(repo)
    bundle = build_bundle(
        repo, rows, dest_root="data/output", output=tmp_path / "remote/tag/bundle.tar.gz"
    )
    release_manifest = tmp_path / "release-manifest.tsv"
    inventory = tmp_path / "inventory.tsv"
    write_manifest(release_manifest, [bundle])
    write_manifest(inventory, rows)
    for row in rows:
        (repo / row.path).unlink()

    report = fetch_release(
        root=repo,
        release_manifest=release_manifest,
        inventory=inventory,
        tag="tag",
        release_base=str(tmp_path / "remote"),
        pattern=r"transcripts/",
    )

    assert report.ok
    assert (repo / "data/output/transcripts/b.json").is_file()
    assert not (repo / "data/output/a.json").exists()


def test_fetch_refuses_a_bundle_with_the_wrong_digest(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    rows = _tree(repo)
    remote = tmp_path / "remote/tag/bundle.tar.gz"
    bundle = build_bundle(repo, rows, dest_root="data/output", output=remote)
    remote.write_bytes(b"not the bundle")
    release_manifest = tmp_path / "release-manifest.tsv"
    inventory = tmp_path / "inventory.tsv"
    write_manifest(release_manifest, [bundle])
    write_manifest(inventory, rows)
    for row in rows:
        (repo / row.path).unlink()

    with pytest.raises(ValueError, match="sha256"):
        fetch_release(
            root=repo,
            release_manifest=release_manifest,
            inventory=inventory,
            tag="tag",
            release_base=str(tmp_path / "remote"),
        )


def test_verification_report_summary_fits_a_console() -> None:
    report = VerificationReport(present=2)
    assert report.ok
    assert "2 release-hosted file(s)" in report.summary()


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    path = tmp_path / "x.bin"
    path.write_bytes(b"abc")
    assert sha256_file(path) == hashlib.sha256(b"abc").hexdigest()


def test_missing_release_inputs_only_reports_listed_absent_files(tmp_path: Path) -> None:
    output = tmp_path / "data" / "output"
    output.mkdir(parents=True)
    (output / "present.json").write_text("{}\n", encoding="utf-8")
    rows = [
        ManifestRow("bundle.tar.gz", 3, "0" * 64, "data/output/present.json"),
        ManifestRow("bundle.tar.gz", 3, "1" * 64, "data/output/absent.json"),
    ]
    write_manifest(output / "release-inventory-2026-12.tsv", rows)

    missing = missing_release_inputs(
        tmp_path, ["data/output/present.json", "data/output/absent.json", "data/output/new.json"]
    )

    assert [row.path for row in missing] == ["data/output/absent.json"]
