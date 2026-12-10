#!/usr/bin/env python3
"""Build, fetch, and verify release-hosted asset bundles.

    python scripts/release_assets.py bundle \
        --root . --dest-root data/output \
        --inventory data/output/release-inventory-2026-12.tsv \
        --asset corpus-full-json-2026-12.tar.gz \
        --output data/output/release-staging/corpus-full-json-2026-12

    python scripts/release_assets.py verify \
        --root . --manifest data/output/release-manifest-2026-12.tsv \
        --inventory data/output/release-inventory-2026-12.tsv

    python scripts/release_assets.py fetch \
        --root . --manifest data/output/release-manifest-2026-12.tsv \
        --inventory data/output/release-inventory-2026-12.tsv \
        --tag corpus-full-json-2026-12 \
        --release-base https://github.com/ActiveInferenceInstitute/Journal_Utilities/releases/download

The same commands serve ActiveInferenceJournal raw layers: point ``--root`` at
the Journal checkout and pass its ``release-manifest-<tag>.tsv`` and
``raw-layers-<tag>.tsv``; the layer manifest is accepted as an inventory.
See docs/pipeline/release-assets.md for the full contract.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from journal_utilities.release_assets import (
    ManifestRow,
    build_bundle,
    fetch_hint,
    fetch_release,
    read_manifest,
    verify_rows,
)


def _bundle(args: argparse.Namespace) -> int:
    rows = read_manifest(args.inventory)
    if args.asset is not None:
        rows = [ManifestRow(args.asset, row.size, row.sha256, row.path) for row in rows]
    asset_row = build_bundle(
        args.root,
        rows,
        dest_root=args.dest_root,
        output=args.output,
    )
    print(
        f"built {asset_row.asset}: {asset_row.size} bytes, sha256 {asset_row.sha256} "
        f"({len(rows)} members)"
    )
    return 0


def _verify(args: argparse.Namespace) -> int:
    rows = read_manifest(args.inventory)
    report = verify_rows(args.root, rows)
    print(report.summary(subject="release-hosted file", fetch_hint=args.fetch_hint))
    if report.ok:
        return 0
    if args.fetch_hint is None:
        print(
            "restore them with: scripts/fetch_release_assets.sh corpus "
            "(or the fetch command in docs/pipeline/release-assets.md)",
            file=sys.stderr,
        )
    return 1


def _fetch(args: argparse.Namespace) -> int:
    report = fetch_release(
        root=args.root,
        release_manifest=args.manifest,
        inventory=args.inventory,
        tag=args.tag,
        release_base=args.release_base,
        cache_dir=args.cache_dir,
        pattern=args.pattern,
        keep=args.keep,
    )
    print(report.summary(subject="release-hosted file"))
    if report.ok:
        return 0
    print(
        fetch_hint(
            manifest=args.manifest,
            inventory=args.inventory,
            tag=args.tag,
            release_base=args.release_base,
            root=args.root,
        ),
        file=sys.stderr,
    )
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    bundle = subparsers.add_parser("bundle", help="build a deterministic tarball")
    bundle.add_argument("--root", type=Path, required=True)
    bundle.add_argument(
        "--dest-root", required=True, help="repository directory the bundle unpacks into"
    )
    bundle.add_argument("--inventory", type=Path, required=True)
    bundle.add_argument("--asset", help="release asset name (default: keep inventory names)")
    bundle.add_argument("--output", type=Path, required=True)
    bundle.set_defaults(handler=_bundle)

    verify = subparsers.add_parser("verify", help="check inventory rows against a tree")
    verify.add_argument("--root", type=Path, required=True)
    verify.add_argument("--inventory", type=Path, required=True)
    verify.add_argument("--fetch-hint", help="command to print when files are missing")
    verify.set_defaults(handler=_verify)

    fetch = subparsers.add_parser("fetch", help="download, verify, and extract a release")
    fetch.add_argument("--root", type=Path, required=True)
    fetch.add_argument("--manifest", type=Path, required=True)
    fetch.add_argument("--inventory", type=Path, required=True)
    fetch.add_argument("--tag", required=True)
    fetch.add_argument("--release-base", required=True)
    fetch.add_argument("--cache-dir", type=Path)
    fetch.add_argument("--pattern", help="only restore paths matching this regular expression")
    fetch.add_argument(
        "--keep", action="store_true", help="keep the downloaded bundle in the cache"
    )
    fetch.set_defaults(handler=_fetch)

    args = parser.parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
