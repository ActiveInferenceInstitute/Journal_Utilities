"""The captions worklist view-count cache honors the 30-day API data limit.

The Data API is never contacted: a fake client is injected.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from scripts import captions_worklist

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


class FakeClient:
    calls: list[list[str]] = []

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key

    def list_videos(self, ids: list[str], part: str = "snippet"):
        FakeClient.calls.append(list(ids))
        assert part == "statistics"
        for vid in ids:
            yield {"id": vid, "statistics": {"viewCount": "42"}}


@pytest.fixture
def journal(tmp_path: Path) -> Path:
    root = tmp_path / "journal"
    root.mkdir()
    (root / "INDEX.json").write_text(
        json.dumps({"items": [{"parts": ["vidA", "vidB"]}]}), encoding="utf-8"
    )
    return root


@pytest.fixture(autouse=True)
def fake_client(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeClient.calls = []
    monkeypatch.setattr("journal_utilities.youtube.client.YouTubeClient", FakeClient)


def test_fresh_cache_is_reused_without_api_calls(journal: Path, tmp_path: Path) -> None:
    cache = tmp_path / "views.json"
    fresh = (NOW - timedelta(days=5)).isoformat()
    cache.write_text(
        json.dumps(
            {
                "schema": 2,
                "entries": {
                    "vidA": {"views": 7, "fetched_at": fresh},
                    "vidB": {"views": 8, "fetched_at": fresh},
                },
            }
        ),
        encoding="utf-8",
    )
    views = captions_worklist.fetch_views(journal, {}, cache, now=NOW)
    assert views == {"vidA": 7, "vidB": 8}
    assert FakeClient.calls == []


def test_expired_entries_are_refetched_and_restamped(journal: Path, tmp_path: Path) -> None:
    cache = tmp_path / "views.json"
    stale = (NOW - timedelta(days=45)).isoformat()
    fresh = (NOW - timedelta(days=1)).isoformat()
    cache.write_text(
        json.dumps(
            {
                "schema": 2,
                "entries": {
                    "vidA": {"views": 1, "fetched_at": stale},
                    "vidB": {"views": 8, "fetched_at": fresh},
                },
            }
        ),
        encoding="utf-8",
    )
    views = captions_worklist.fetch_views(journal, {}, cache, now=NOW)
    assert views == {"vidA": 42, "vidB": 8}
    assert FakeClient.calls == [["vidA"]]
    entries = json.loads(cache.read_text(encoding="utf-8"))["entries"]
    assert entries["vidA"]["fetched_at"] == NOW.isoformat()
    assert entries["vidB"]["fetched_at"] == fresh


def test_manifest_views_are_not_written_to_the_cache(journal: Path, tmp_path: Path) -> None:
    cache = tmp_path / "views.json"
    captions_worklist.fetch_views(journal, {"vidA": 99}, cache, now=NOW)
    entries = json.loads(cache.read_text(encoding="utf-8"))["entries"]
    assert set(entries) == {"vidB"}
