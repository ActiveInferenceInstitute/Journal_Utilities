"""Rule-1 guarantees for the YouTube metadata sync script.

All tests use fakes; the Data API is never contacted (Rule: unit tests prove
behavior against injected clients).
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from scripts.sync_youtube_metadata import (
    SyncContext,
    backup_snippet,
    build_target_description,
    load_journal_index,
    sync_videos,
)

from journal_utilities.ingest.enumerate import DEFAULT_CHANNEL_ID
from journal_utilities.youtube.client import QuotaLedger


@dataclass
class FakeSnippet:
    video_id: str
    title: str = "Live Title"
    description: str = "Live description with abstract and credits."
    category_id: str = "27"
    tags: list[str] = field(default_factory=list)
    default_language: str | None = None
    channel_id: str = DEFAULT_CHANNEL_ID


class FakeClient:
    """Fake of journal_utilities.youtube.client.YouthTubeClient surface used here."""

    def __init__(self, snippets: dict[str, FakeSnippet], fail_ids: set[str] | None = None):
        self.snippets = snippets
        self.fail_ids = fail_ids or set()
        self.updates: list[tuple[str, str]] = []
        self.update_calls = 0

    def get_video_snippet(self, video_id: str):
        if video_id in self.fail_ids:
            return None  # fetch failed / video absent — no fallback exists
        return self.snippets.get(video_id)

    def update_video_snippet(self, snippet, *, dry_run: bool):
        assert dry_run is False
        self.update_calls += 1
        self.updates.append((snippet.video_id, snippet.description))
        return type("R", (), {"success": True, "error": None, "dry_run": False})()


def make_context(tmp_path: Path, client: FakeClient, index_items: list[dict], apply: bool):
    index_path = tmp_path / "INDEX.json"
    index_path.write_text(json.dumps({"items": index_items}), encoding="utf-8")
    return SyncContext(
        client=client,
        ledger=QuotaLedger(budget=10_000),
        item_index=load_journal_index(tmp_path),
        chapters_map={},
        apply=apply,
        verify=False,
        backup_dir=tmp_path / "backup",
    )


INDEX_ITEMS = [
    {
        "path": "data/video/activeinferenceinstitute/Series/Series_001",
        "series": "Series",
        "item": "Series_001",
        "has_transcript": True,
        "parts": ["vid_known"],
    },
    {
        "path": "data/video/activeinferenceinstitute/Series/Series_002",
        "series": "Series",
        "item": "Series_002",
        "has_transcript": True,
        "parts": ["vid_backup"],
    },
]


def test_no_write_when_snippet_fetch_fails(tmp_path, caplog):
    """Rule 1: no Data API snippet -> no write, even with --apply."""
    client = FakeClient(snippets={}, fail_ids={"vid_ghost"})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    targets = [{"id": "vid_ghost", "title": "Manifest title", "description": ""}]
    with caplog.at_level(logging.ERROR):
        updated = sync_videos(ctx, targets)
    assert updated == 0
    assert client.update_calls == 0
    assert "refusing to write" in caplog.text


def test_no_write_without_api_fetched_snippet(tmp_path):
    """The api_fetched set gates writes: unknown video never enters it."""
    client = FakeClient(snippets={})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    targets = [{"id": "vid_unknown"}]
    sync_videos(ctx, targets)
    assert "vid_unknown" not in ctx.api_fetched
    assert client.update_calls == 0
    assert not (tmp_path / "backup" / "vid_unknown").exists()


def test_apply_writes_only_after_api_fetch_and_backup(tmp_path):
    client = FakeClient(snippets={"vid_known": FakeSnippet("vid_known")})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    updated = sync_videos(ctx, [{"id": "vid_known"}])
    assert updated == 1
    assert client.update_calls == 1
    backups = list((tmp_path / "backup" / "vid_known").glob("*.json"))
    assert len(backups) == 1
    payload = json.loads(backups[0].read_text(encoding="utf-8"))
    assert payload["video_id"] == "vid_known"
    assert payload["snippet"]["description"] == "Live description with abstract and credits."


def test_idempotent_run_skips_write(tmp_path, caplog, monkeypatch):
    """A video whose live snippet already matches the plan costs 1 read, not
    a 50-unit videos.update."""
    import scripts.sync_youtube_metadata as sync_mod

    client = FakeClient(snippets={"vid_known": FakeSnippet("vid_known", tags=["a", "b"])})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    monkeypatch.setattr(sync_mod, "build_target_description", lambda vid, raw, c: raw)
    monkeypatch.setattr(sync_mod, "derive_video_tags", lambda title, tags: list(tags))
    with caplog.at_level(logging.INFO):
        updated = sync_videos(ctx, [{"id": "vid_known"}])
    assert updated == 0
    assert client.update_calls == 0
    assert "no change, skipping write" in caplog.text
    assert not (tmp_path / "backup" / "vid_known").exists()


def test_dry_run_default_never_writes(tmp_path):
    client = FakeClient(snippets={"vid_known": FakeSnippet("vid_known")})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=False)
    updated = sync_videos(ctx, [{"id": "vid_known"}])
    assert updated == 0
    assert client.update_calls == 0


def test_apply_resolves_transcript_link_via_index(tmp_path):
    client = FakeClient(snippets={"vid_known": FakeSnippet("vid_known")})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    sync_videos(ctx, [{"id": "vid_known"}])
    description = client.updates[0][1]
    assert "tree/main/data/video/activeinferenceinstitute/Series/Series_001" in description
    assert "blob/main/transcripts" not in description


def test_unmapped_video_writes_without_guessed_link(tmp_path):
    client = FakeClient(snippets={"vid_lost": FakeSnippet("vid_lost")})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    sync_videos(ctx, [{"id": "vid_lost"}])
    description = client.updates[0][1]
    assert "Full Transcript" not in description


def test_quota_exhaustion_stops_batch(tmp_path):
    client = FakeClient(snippets={f"vid{i}": FakeSnippet(f"vid{i}") for i in range(5)})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    ctx.ledger = QuotaLedger(budget=102)  # two full (1 read + 50 update) cycles
    updated = sync_videos(ctx, [{"id": f"vid{i}"} for i in range(5)])
    assert updated == 2
    assert ctx.ledger.spent == 102
    assert ctx.failures == 1
    assert ctx.quota_exhausted


def test_build_target_description_uses_index(tmp_path):
    client = FakeClient({})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=False)
    desc = build_target_description("vid_known", "base", ctx)
    assert "Series_001" in desc
    lost = build_target_description("vid_unknown", "base", ctx)
    assert "Full Transcript" not in lost


def test_backup_snippet_writes_timestamped_json(tmp_path):
    snippet = FakeSnippet("v1")
    path = backup_snippet("v1", snippet, backup_dir=tmp_path / "b")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["snippet"]["title"] == "Live Title"
    assert path.parent == tmp_path / "b" / "v1"
    assert path.suffix == ".json"


def test_load_journal_index_requires_file(tmp_path):
    with pytest.raises(SystemExit):
        load_journal_index(tmp_path)


@pytest.mark.parametrize("matches", [True, False])
def test_settle_is_between_successful_write_and_verification(
    tmp_path, monkeypatch, caplog, matches
):
    events = []

    class Client(FakeClient):
        def get_video_snippet(self, video_id):
            events.append("read")
            return super().get_video_snippet(video_id)

        def update_video_snippet(self, snippet, *, dry_run):
            events.append("write")
            if matches:
                self.snippets[snippet.video_id] = snippet
            return super().update_video_snippet(snippet, dry_run=dry_run)

    client = Client({"vid_known": FakeSnippet("vid_known")})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    ctx.verify = True
    ctx.settle = 18
    monkeypatch.setattr("time.sleep", events.append)
    with caplog.at_level(logging.INFO):
        assert sync_videos(ctx, [{"id": "vid_known"}]) == 1
    assert events == ["read", "write", 18, "read"]
    assert ctx.ledger.spent == 52
    assert ctx.failures == int(not matches)
    assert ("Verification PASSED for vid_known" in caplog.text) == matches


def test_matching_live_snippet_is_verified_without_wait_or_write(tmp_path, monkeypatch, caplog):
    client = FakeClient({"vid_known": FakeSnippet("vid_known")})
    ctx = make_context(tmp_path, client, INDEX_ITEMS, apply=True)
    ctx.verify = True
    ctx.settle = 18
    monkeypatch.setattr("scripts.sync_youtube_metadata.time.sleep", lambda seconds: pytest.fail())
    monkeypatch.setattr("scripts.sync_youtube_metadata.build_target_description", lambda v, d, c: d)
    monkeypatch.setattr("scripts.sync_youtube_metadata.derive_video_tags", lambda title, tags: tags)
    with caplog.at_level(logging.INFO):
        assert sync_videos(ctx, [{"id": "vid_known"}]) == 0
    assert "Verification PASSED for vid_known" in caplog.text
    assert ctx.ledger.spent == 1
    assert ctx.failures == client.update_calls == 0


def test_negative_settle_is_rejected_before_api_access(monkeypatch):
    from scripts.sync_youtube_metadata import main

    monkeypatch.setattr(
        "journal_utilities.youtube.client.YouTubeClient",
        lambda **kw: pytest.fail("unexpected API client"),
    )
    monkeypatch.setattr("sys.argv", ["sync", "--apply", "--verify", "--settle=-1"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
