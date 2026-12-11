#!/usr/bin/env python3
"""Delete locally stored YouTube API data older than 30 days.

YouTube API Services Developer Policies III.E.4 require stored API data to be
refreshed or deleted within 30 calendar days. This command covers the working
files the pipeline writes from API responses:

- ``data/output/yt_backup/**/*.json``: pre-update snapshots
- ``data/output/audit_live_descriptions.json``: live-description audit report
- ``data/output/captions_views_cache.json``: view counts (expired entries only)

Dry-run by default; add ``--apply`` to delete. Use ``--also DIR`` (repeatable) for
snapshot folders kept elsewhere, such as a private scratch backup directory.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from journal_utilities.youtube.retention import (
    API_DATA_MAX_AGE_DAYS,
    purge_stale_files,
    read_views_cache,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROOT = REPO_ROOT / "data/output"
VIEWS_CACHE = DEFAULT_ROOT / "captions_views_cache.json"
PATTERNS = ("yt_backup/**/*.json", "audit_live_descriptions.json")

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("purge_api_cache")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="pipeline output dir")
    parser.add_argument(
        "--also",
        type=Path,
        action="append",
        default=[],
        help="extra directory whose *.json files are purged on the same rule (repeatable)",
    )
    parser.add_argument("--days", type=int, default=API_DATA_MAX_AGE_DAYS, help="max age in days")
    parser.add_argument("--apply", action="store_true", help="delete (default is a dry run)")
    args = parser.parse_args(argv)

    stale = purge_stale_files(args.root, PATTERNS, apply=args.apply, days=args.days)
    for extra in args.also:
        stale += purge_stale_files(extra, ("**/*.json",), apply=args.apply, days=args.days)

    verb = "deleted" if args.apply else "would delete"
    for path in stale:
        logger.info("%s %s", verb, path)
    logger.info("%s %d stale file(s) older than %d days", verb, len(stale), args.days)

    cache = args.root / VIEWS_CACHE.name
    if args.apply:
        kept = read_views_cache(cache, days=args.days)  # prunes expired entries on read
        logger.info("view cache: %d fresh entr%s kept", len(kept), "y" if len(kept) == 1 else "ies")
    elif cache.is_file():
        logger.info("view cache: expired entries are pruned on --apply or on the next fetch")
    return 0


if __name__ == "__main__":
    sys.exit(main())
