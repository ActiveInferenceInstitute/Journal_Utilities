"""30-day retention for locally stored YouTube API data.

The YouTube API Services Developer Policies (III.E.4) say stored API Data must
be refreshed or deleted within 30 calendar days. Statistics read with an API
key only (Non-Authorized Data) must not be stored longer than that at all.

This module gives local tooling two things:

- a view-count cache whose entries carry their own fetch time and expire after
  :data:`API_DATA_MAX_AGE_DAYS`;
- a purge helper for API-derived working files (pre-update snapshots, audit
  reports) whose modification time is older than the limit.

Nothing here talks to YouTube.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: Developer Policies III.E.4: delete or refresh stored API data after 30 days.
API_DATA_MAX_AGE_DAYS = 30

VIEWS_CACHE_SCHEMA = 2


def utcnow() -> datetime:
    """Timezone-aware current time (a seam for tests)."""
    return datetime.now(UTC)


def _cutoff(now: datetime | None, days: int) -> datetime:
    return (now or utcnow()) - timedelta(days=days)


def find_stale_files(
    root: Path,
    patterns: Iterable[str],
    *,
    now: datetime | None = None,
    days: int = API_DATA_MAX_AGE_DAYS,
) -> list[Path]:
    """Files under ``root`` matching any glob in ``patterns`` older than ``days``."""
    cutoff = _cutoff(now, days)
    stale: dict[Path, None] = {}
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            if not path.is_file():
                continue
            modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            if modified < cutoff:
                stale[path] = None
    return list(stale)


def purge_stale_files(
    root: Path,
    patterns: Sequence[str],
    *,
    apply: bool = False,
    now: datetime | None = None,
    days: int = API_DATA_MAX_AGE_DAYS,
) -> list[Path]:
    """Return stale files and, when ``apply`` is true, delete them.

    Dry-run by default: nothing is removed unless ``apply`` is set.
    """
    stale = find_stale_files(root, patterns, now=now, days=days)
    if apply:
        for path in stale:
            path.unlink(missing_ok=True)
            logger.info("deleted stale API data: %s", path)
    return stale


def _parse_time(value: Any) -> datetime | None:  # noqa: ANN401
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def read_views_cache(
    path: Path,
    *,
    now: datetime | None = None,
    days: int = API_DATA_MAX_AGE_DAYS,
) -> dict[str, dict[str, Any]]:
    """Load the view-count cache and drop entries older than ``days``.

    Returns ``{video_id: {"views": int, "fetched_at": iso8601}}``. The file is
    rewritten without expired entries, and deleted when nothing is left, so a
    stale cache never lingers on disk. A legacy flat ``{video_id: views}`` file
    carries no per-entry time, so its entries take the file's modification time.
    """
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raw = None
    if not isinstance(raw, dict):
        return {}

    cutoff = _cutoff(now, days)
    entries: dict[str, dict[str, Any]] = {}
    changed = False
    if raw.get("schema") == VIEWS_CACHE_SCHEMA and isinstance(raw.get("entries"), dict):
        source = raw["entries"]
    else:
        changed = True  # legacy layout: rewrite with per-entry timestamps
        modified = datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
        source = {
            k: {"views": v, "fetched_at": modified}
            for k, v in raw.items()
            if isinstance(v, int) and not isinstance(v, bool)
        }

    for vid, entry in source.items():
        views = entry.get("views") if isinstance(entry, dict) else None
        fetched = _parse_time(entry.get("fetched_at")) if isinstance(entry, dict) else None
        if not isinstance(views, int) or isinstance(views, bool) or fetched is None:
            changed = True
            continue
        if fetched < cutoff:
            changed = True
            continue
        entries[str(vid)] = {"views": views, "fetched_at": fetched.isoformat()}

    if changed:
        write_views_cache(path, entries)
    return entries


def write_views_cache(path: Path, entries: dict[str, dict[str, Any]]) -> None:
    """Persist ``entries``; remove the file when there are none."""
    if not entries:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": VIEWS_CACHE_SCHEMA, "entries": entries}
    path.write_text(json.dumps(payload, indent=1, sort_keys=True), encoding="utf-8")
