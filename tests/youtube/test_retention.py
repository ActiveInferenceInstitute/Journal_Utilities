"""30-day retention for locally stored YouTube API data (Developer Policies III.E.4)."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from journal_utilities.youtube.retention import (
    API_DATA_MAX_AGE_DAYS,
    find_stale_files,
    purge_stale_files,
    read_views_cache,
    write_views_cache,
)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def _age(path: Path, days: float) -> None:
    ts = (NOW - timedelta(days=days)).timestamp()
    os.utime(path, (ts, ts))


def _touch(path: Path, days: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}", encoding="utf-8")
    _age(path, days)
    return path


def test_limit_is_thirty_days() -> None:
    assert API_DATA_MAX_AGE_DAYS == 30


def test_find_stale_files_uses_age_cutoff(tmp_path: Path) -> None:
    old = _touch(tmp_path / "yt_backup/abc/old.json", 31)
    _touch(tmp_path / "yt_backup/abc/new.json", 29)
    assert find_stale_files(tmp_path, ["yt_backup/**/*.json"], now=NOW) == [old]


def test_purge_is_dry_run_by_default(tmp_path: Path) -> None:
    old = _touch(tmp_path / "yt_backup/abc/old.json", 45)
    assert purge_stale_files(tmp_path, ["yt_backup/**/*.json"], now=NOW) == [old]
    assert old.exists()


def test_purge_apply_deletes_only_stale(tmp_path: Path) -> None:
    old = _touch(tmp_path / "yt_backup/abc/old.json", 45)
    fresh = _touch(tmp_path / "yt_backup/abc/fresh.json", 1)
    purge_stale_files(tmp_path, ["yt_backup/**/*.json"], apply=True, now=NOW)
    assert not old.exists()
    assert fresh.exists()


def test_views_cache_drops_expired_entries_and_rewrites(tmp_path: Path) -> None:
    path = tmp_path / "views.json"
    write_views_cache(
        path,
        {
            "old": {"views": 10, "fetched_at": (NOW - timedelta(days=31)).isoformat()},
            "new": {"views": 20, "fetched_at": (NOW - timedelta(days=2)).isoformat()},
        },
    )
    kept = read_views_cache(path, now=NOW)
    assert set(kept) == {"new"}
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert set(on_disk["entries"]) == {"new"}


def test_views_cache_file_removed_when_everything_expired(tmp_path: Path) -> None:
    path = tmp_path / "views.json"
    write_views_cache(
        path, {"old": {"views": 1, "fetched_at": (NOW - timedelta(days=60)).isoformat()}}
    )
    assert read_views_cache(path, now=NOW) == {}
    assert not path.exists()


def test_legacy_flat_cache_takes_file_mtime(tmp_path: Path) -> None:
    path = tmp_path / "views.json"
    path.write_text(json.dumps({"a": 5, "b": 6}), encoding="utf-8")
    _age(path, 40)
    assert read_views_cache(path, now=NOW) == {}
    assert not path.exists()

    path.write_text(json.dumps({"a": 5}), encoding="utf-8")
    _age(path, 3)
    kept = read_views_cache(path, now=NOW)
    assert kept["a"]["views"] == 5
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == 2


def test_missing_or_corrupt_cache_reads_as_empty(tmp_path: Path) -> None:
    assert read_views_cache(tmp_path / "none.json", now=NOW) == {}
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert read_views_cache(bad, now=NOW) == {}
