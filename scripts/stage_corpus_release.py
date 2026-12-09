#!/usr/bin/env python3
"""Stage new full-detail transcript JSONs for a dated GitHub release.

After the 2026-12 snapshot (``corpus-full-json-2026-12``), the pipelines keep
writing ``data/output/**.json``.  Those files are gitignored, so this script is
the publishing step: it selects full-detail transcript JSONs that are new or
changed relative to every ``release-inventory-*.tsv``, bundles them deterministically, and
writes the tracked manifests for a new dated release.

``data/output/release-manifest-<date>.tsv`` (bundle digests) and
``data/output/release-inventory-<date>.tsv`` (per-member digests) are the only
files to commit.  A release holds at most 1,000 assets; members are grouped into
bundles of at most ``--max-members`` so a batch can exceed that count safely.

Usage:
    python scripts/stage_corpus_release.py --date 2026-12-15
    python scripts/stage_corpus_release.py --date 2026-12-15 --dry-run
    python scripts/stage_corpus_release.py --date 2026-12 --scope all   # rebuild a snapshot

Then follow docs/pipeline/release-assets.md: commit the manifests in a PR, add a
row to agents/release-requests.tsv, and let the supervisor upload and verify.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path, PurePosixPath

from journal_utilities.release_assets import (
    ManifestRow,
    build_bundle,
    read_manifest,
    sha256_file,
    write_manifest,
)

OUTPUT_ROOT = "data/output"
REPO_ROOT = Path(__file__).resolve().parents[1]
DATE_PATTERN = re.compile(r"\d{4}-\d{2}(?:-\d{2})?")

#: A top-level full-detail transcript: ``<id>.json``, ``youtube_<id>.json``,
#: ``<id>_sessNN.json``, or a title ending in ``[<id>].json``.
FULL_NAME = re.compile(r"(?:youtube_)?[A-Za-z0-9_-]{11}(?:_sess\d+)?\.json")
BRACKET_ID = re.compile(r"\[[A-Za-z0-9_-]{11}\]\.json$")

#: Aggregates live in data/output/ too and stay tracked; they are never corpus members.
STATE_NAMES = {
    "channel_videos.json",
    "download_manifest.json",
    "captions_views_cache.json",
    "playlists.json",
    "private_videos.json",
}


@dataclass
class CorpusPlan:
    """What a staging run selected and wrote."""

    tag: str
    rows: list[ManifestRow]
    assets: list[ManifestRow] = field(default_factory=list)
    manifest_path: Path | None = None
    inventory_path: Path | None = None
    staging_dir: Path | None = None

    @property
    def total_bytes(self) -> int:
        """Sum of member sizes."""
        return sum(row.size for row in self.rows)


def is_full_json(relative_path: str) -> bool:
    """Whether a repository-relative path is a full-detail transcript JSON."""
    path = PurePosixPath(relative_path)
    name = path.name
    if name in STATE_NAMES or name.endswith(".simple.json"):
        return False
    if len(path.parts) == 3 and path.parts[:2] == ("data", "output"):
        return bool(FULL_NAME.fullmatch(name) or BRACKET_ID.search(name))
    if len(path.parts) == 4 and path.parts[:3] == ("data", "output", "transcripts"):
        return bool(FULL_NAME.fullmatch(name))
    return False


def full_json_paths(root: Path) -> list[Path]:
    """Every full-detail transcript JSON under ``data/output``, sorted."""
    output = root / OUTPUT_ROOT
    if not output.is_dir():
        return []
    paths = [
        path
        for path in output.rglob("*.json")
        if is_full_json(path.relative_to(root).as_posix())
    ]
    return sorted(paths)


def listed_digests(root: Path) -> dict[str, str]:
    """Newest recorded digest for every path in any ``release-inventory-*.tsv``."""
    listed: dict[str, str] = {}
    for inventory in sorted((root / OUTPUT_ROOT).glob("release-inventory-*.tsv")):
        for row in read_manifest(inventory):
            listed[row.path] = row.sha256
    return listed


def _split(rows: list[ManifestRow], size: int) -> list[list[ManifestRow]]:
    return [rows[index : index + size] for index in range(0, len(rows), size)]


def plan_corpus(
    root: Path,
    *,
    date: str,
    scope: str = "new",
    max_members: int = 1000,
    write: bool = True,
    staging_dir: Path | None = None,
) -> CorpusPlan:
    """Select transcript JSONs, bundle them, and optionally write the manifests."""
    if not DATE_PATTERN.fullmatch(date):
        raise ValueError(f"date {date!r} must look like YYYY-MM or YYYY-MM-DD")
    if scope not in {"new", "all"}:
        raise ValueError(f"unknown scope {scope!r}")
    if max_members < 1:
        raise ValueError("max_members must be positive")

    tag = f"corpus-full-json-{date}"
    candidates = full_json_paths(root)
    if scope == "new":
        already = listed_digests(root)
        candidates = [
            path
            for path in candidates
            if already.get(path.relative_to(root).as_posix()) != sha256_file(path)
        ]
    if not candidates:
        return CorpusPlan(tag=tag, rows=[])

    members = [
        ManifestRow(
            asset="",
            size=path.stat().st_size,
            sha256=sha256_file(path),
            path=path.relative_to(root).as_posix(),
        )
        for path in candidates
    ]
    parts = _split(members, max_members)
    assigned: list[ManifestRow] = []
    for index, part in enumerate(parts, start=1):
        asset = f"{tag}.tar.gz" if len(parts) == 1 else f"{tag}-part{index}.tar.gz"
        assigned.extend(
            ManifestRow(asset, row.size, row.sha256, row.path) for row in part
        )

    plan = CorpusPlan(tag=tag, rows=assigned)
    if not write:
        return plan

    destination = staging_dir or (root / OUTPUT_ROOT / "release-staging" / tag)
    destination.mkdir(parents=True, exist_ok=True)
    for index, part in enumerate(_split(assigned, max_members), start=1):
        asset_row = build_bundle(
            root,
            part,
            dest_root=OUTPUT_ROOT,
            output=destination / part[0].asset,
        )
        plan.assets.append(asset_row)
        print(f"  built {asset_row.asset}: {asset_row.size} bytes, {len(part)} members")

    plan.manifest_path = root / OUTPUT_ROOT / f"release-manifest-{date}.tsv"
    plan.inventory_path = root / OUTPUT_ROOT / f"release-inventory-{date}.tsv"
    write_manifest(plan.manifest_path, plan.assets)
    write_manifest(plan.inventory_path, assigned)
    plan.staging_dir = destination
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument(
        "--date",
        default=_date.today().isoformat(),
        help="release date suffix (YYYY-MM or YYYY-MM-DD; default: today)",
    )
    parser.add_argument(
        "--scope",
        choices=("new", "all"),
        default="new",
        help="new: files not in any inventory; all: every full JSON in the tree",
    )
    parser.add_argument(
        "--max-members",
        type=int,
        default=1000,
        help="members per bundle (default: 1000, the GitHub asset limit)",
    )
    parser.add_argument("--staging-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    plan = plan_corpus(
        args.root,
        date=args.date,
        scope=args.scope,
        max_members=args.max_members,
        write=not args.dry_run,
        staging_dir=args.staging_dir,
    )
    if not plan.rows:
        print(f"{plan.tag}: no full-detail transcript JSONs to publish")
        return 0
    print(
        f"{plan.tag}: {len(plan.rows)} file(s), {plan.total_bytes / 1e6:.1f} MB "
        f"in {len(plan.assets) or '?'} bundle(s)"
    )
    if args.dry_run:
        for row in plan.rows[:10]:
            print(f"  {row.path} ({row.size} bytes)")
        if len(plan.rows) > 10:
            print(f"  ... and {len(plan.rows) - 10} more")
        return 0
    print(f"  manifest:  {plan.manifest_path}")
    print(f"  inventory: {plan.inventory_path}")
    print(f"  bundles:   {plan.staging_dir}")
    print(
        "next: commit the two TSVs in a PR, add a row to agents/release-requests.tsv, "
        "then let the supervisor upload and verify (docs/pipeline/release-assets.md)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
