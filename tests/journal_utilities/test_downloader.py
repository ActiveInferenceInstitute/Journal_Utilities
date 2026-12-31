"""
Tests for per-video download engine (downloader.py).

Offline tests stub external I/O and use real files. Network tests use a known
short Active Inference video to validate real transcript and audio downloads.
Focus: transcripts and audio (per user requirement).
"""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

from journal_utilities.download.downloader import (
    DownloadResult,
    DownloadStatus,
    VideoDownloadSummary,
    _convert_vtt_to_text,
    _download_transcript_ytdlp,
    download_all,
    download_audio,
    download_transcript,
    download_video,
    load_download_manifest,
    save_download_manifest,
)

from ._live_youtube import live_youtube

# A known short Active Inference video for real download tests
# "Generalized Coordinates in RxInfer.jl" — 9 min, has auto-captions
KNOWN_VIDEO_ID = "qUJK1IDxKzg"

# ---------------------------------------------------------------------------
# DownloadResult / DownloadStatus
# ---------------------------------------------------------------------------


class TestDownloadResult:
    """Tests for the DownloadResult dataclass."""

    def test_success_result(self):
        r = DownloadResult(
            video_id="abc123",
            asset_type="transcript",
            status=DownloadStatus.SUCCESS,
            path="/tmp/abc123.txt",
        )
        assert r.status == DownloadStatus.SUCCESS
        assert r.error is None
        assert r.path == "/tmp/abc123.txt"

    def test_failed_result(self):
        r = DownloadResult(
            video_id="abc123",
            asset_type="audio",
            status=DownloadStatus.FAILED,
            error="Network error",
        )
        assert r.status == DownloadStatus.FAILED
        assert "Network" in r.error

    def test_skipped_result(self):
        r = DownloadResult(
            video_id="abc123",
            asset_type="video",
            status=DownloadStatus.SKIPPED,
        )
        assert r.status == DownloadStatus.SKIPPED

    def test_status_enum_values(self):
        """Enum values are correct strings for JSON serialization."""
        assert DownloadStatus.SUCCESS.value == "success"
        assert DownloadStatus.SKIPPED.value == "skipped"
        assert DownloadStatus.FAILED.value == "failed"

    def test_duration_default(self):
        r = DownloadResult("v1", "transcript", DownloadStatus.SUCCESS)
        assert r.duration_seconds == 0.0


class TestVideoDownloadSummary:
    """Tests for VideoDownloadSummary dataclass."""

    def test_timestamp_auto_set(self):
        s = VideoDownloadSummary(video_id="v1")
        assert len(s.timestamp) > 10
        assert "T" in s.timestamp
        assert len(s.results) == 0

    def test_results_accumulate(self):
        s = VideoDownloadSummary(video_id="v1")
        s.results.append(DownloadResult("v1", "transcript", DownloadStatus.SUCCESS))
        s.results.append(DownloadResult("v1", "audio", DownloadStatus.FAILED, error="err"))
        assert len(s.results) == 2


# ---------------------------------------------------------------------------
# VTT to text conversion (real file I/O)
# ---------------------------------------------------------------------------


class TestConvertVttToText:
    """Tests for _convert_vtt_to_text helper. Uses real file operations."""

    def test_basic_conversion(self, tmp_path: Path):
        vtt_content = """WEBVTT
Kind: captions
Language: en

00:00:01.000 --> 00:00:05.000
Hello world

00:00:05.000 --> 00:00:10.000
This is a test

00:00:10.000 --> 00:00:15.000
Hello world
"""
        vtt = tmp_path / "test.vtt"
        txt = tmp_path / "test.txt"
        vtt.write_text(vtt_content)

        _convert_vtt_to_text(vtt, txt)

        result = txt.read_text()
        assert "Hello world" in result
        assert "This is a test" in result
        # Legitimate later repetition is preserved (no global dedup).
        assert result.count("Hello world") == 2

    def test_preserves_numeric_dialogue_and_collapses_adjacent_rollover(self, tmp_path: Path):
        vtt_content = """WEBVTT

00:00:01.000 --> 00:00:05.000
Rolling line

00:00:05.000 --> 00:00:10.000
Rolling line
Second line

00:00:10.000 --> 00:00:15.000
1984

00:00:15.000 --> 00:00:20.000
1984
"""
        vtt = tmp_path / "test.vtt"
        txt = tmp_path / "test.txt"
        vtt.write_text(vtt_content)

        _convert_vtt_to_text(vtt, txt)

        assert txt.read_text().splitlines() == ["Rolling line", "Second line", "1984"]

    def test_strips_html_tags(self, tmp_path: Path):
        vtt_content = """WEBVTT

00:00:01.000 --> 00:00:05.000
<c>Hello</c> <00:00:02.345>world

00:00:05.000 --> 00:00:10.000
Clean line
"""
        vtt = tmp_path / "test.vtt"
        txt = tmp_path / "test.txt"
        vtt.write_text(vtt_content)

        _convert_vtt_to_text(vtt, txt)

        result = txt.read_text()
        assert "<c>" not in result
        assert "<00:" not in result
        assert "Hello" in result

    def test_skips_timestamps_and_indices(self, tmp_path: Path):
        vtt_content = """WEBVTT

1
00:00:01.000 --> 00:00:05.000
First line

2
00:00:05.000 --> 00:00:10.000
Second line
"""
        vtt = tmp_path / "test.vtt"
        txt = tmp_path / "test.txt"
        vtt.write_text(vtt_content)

        _convert_vtt_to_text(vtt, txt)

        result = txt.read_text()
        assert "-->" not in result
        assert "First line" in result
        assert "Second line" in result

    def test_empty_vtt(self, tmp_path: Path):
        """Empty VTT produces empty text file."""
        vtt = tmp_path / "empty.vtt"
        txt = tmp_path / "empty.txt"
        vtt.write_text("WEBVTT\n\n")

        _convert_vtt_to_text(vtt, txt)

        assert txt.read_text() == ""

    def test_vtt_with_note_blocks(self, tmp_path: Path):
        """NOTE blocks are skipped."""
        vtt_content = """WEBVTT

NOTE This is a comment

00:00:01.000 --> 00:00:05.000
Actual content
"""
        vtt = tmp_path / "test.vtt"
        txt = tmp_path / "test.txt"
        vtt.write_text(vtt_content)

        _convert_vtt_to_text(vtt, txt)

        result = txt.read_text()
        assert "NOTE" not in result
        assert "comment" not in result
        assert "Actual content" in result


# ---------------------------------------------------------------------------
# Skip-if-exists logic (real file I/O, no network)
# ---------------------------------------------------------------------------


class TestSkipExisting:
    """Tests for skip-if-exists logic using real file operations."""

    def test_transcript_skip_existing(self, tmp_path: Path):
        """Skip download when transcript already exists."""
        video_id = "abc12345678"
        transcript_dir = tmp_path / "transcripts"
        transcript_dir.mkdir()
        (transcript_dir / f"{video_id}.txt").write_text("existing transcript")

        result = download_transcript(video_id, tmp_path, skip_existing=True)
        assert result.status == DownloadStatus.SKIPPED
        assert result.path is not None
        assert f"{video_id}.txt" in result.path

    def test_audio_skip_existing(self, tmp_path: Path):
        """Skip download when audio already exists."""
        video_id = "abc12345678"
        audio_dir = tmp_path / "audio"
        audio_dir.mkdir()
        (audio_dir / f"{video_id}.mp3").write_text("fake audio")

        result = download_audio(video_id, tmp_path, audio_format="mp3", skip_existing=True)
        assert result.status == DownloadStatus.SKIPPED
        assert f"{video_id}.mp3" in result.path

    def test_video_skip_existing(self, tmp_path: Path):
        """Skip download when video already exists."""
        video_id = "abc12345678"
        video_dir = tmp_path / "video"
        video_dir.mkdir()
        (video_dir / f"{video_id}.mp4").write_text("fake video")

        result = download_video(video_id, tmp_path, skip_existing=True)
        assert result.status == DownloadStatus.SKIPPED


class TestInputValidation:
    """Malformed IDs and partial artifacts must never produce SUCCESS."""

    def test_traversal_video_id_is_rejected_before_path_use(self, tmp_path: Path):
        for bad in ("../../escape", "abc/def", "toolong123456", "short", ""):
            assert download_transcript(bad, tmp_path).status == DownloadStatus.FAILED
            assert download_audio(bad, tmp_path).status == DownloadStatus.FAILED
            assert download_video(bad, tmp_path).status == DownloadStatus.FAILED
        assert list(tmp_path.rglob("*.*")) == []

    def test_audio_part_sidecar_is_not_reported_as_complete(self, tmp_path: Path):
        video_id = "abc12345678"
        audio_dir = tmp_path / "audio"
        audio_dir.mkdir(parents=True)
        (audio_dir / f"{video_id}.mp3.part").write_text("partial")

        class Proc:
            returncode = 0

        with patch("journal_utilities.download.downloader.subprocess.run", return_value=Proc()):
            result = download_audio(video_id, tmp_path, audio_format="mp3", skip_existing=False)

        assert result.status == DownloadStatus.FAILED
        assert "no audio file" in (result.error or "")

    def test_video_part_sidecar_is_not_reported_as_complete(self, tmp_path: Path):
        video_id = "abc12345678"
        video_dir = tmp_path / "video"
        video_dir.mkdir(parents=True)
        (video_dir / f"{video_id}.mp4.part").write_text("partial")

        class Proc:
            returncode = 0

        with patch("journal_utilities.download.downloader.subprocess.run", return_value=Proc()):
            result = download_video(video_id, tmp_path, skip_existing=False)

        assert result.status == DownloadStatus.FAILED
        assert "no video file" in (result.error or "")


# ---------------------------------------------------------------------------
# Download manifest persistence (real file I/O)
# ---------------------------------------------------------------------------


class TestDownloadManifest:
    """Tests for save/load download manifest using real file operations."""

    def test_round_trip(self, tmp_path: Path):
        summaries = [
            VideoDownloadSummary(
                video_id="v1",
                results=[
                    DownloadResult("v1", "transcript", DownloadStatus.SUCCESS, path="/x/v1.txt"),
                    DownloadResult("v1", "audio", DownloadStatus.FAILED, error="timeout"),
                ],
            ),
            VideoDownloadSummary(
                video_id="v2",
                results=[
                    DownloadResult("v2", "transcript", DownloadStatus.SKIPPED),
                ],
            ),
        ]

        path = tmp_path / "manifest.json"
        save_download_manifest(summaries, path)
        assert path.exists()

        loaded = load_download_manifest(path)
        assert len(loaded) == 2
        assert loaded[0].video_id == "v1"
        assert len(loaded[0].results) == 2
        assert loaded[0].results[0].status == DownloadStatus.SUCCESS
        assert loaded[0].results[1].error == "timeout"
        assert loaded[1].results[0].status == DownloadStatus.SKIPPED

    def test_manifest_json_structure(self, tmp_path: Path):
        """Saved manifest has expected structure."""
        path = tmp_path / "m.json"
        save_download_manifest([], path)

        data = json.loads(path.read_text())
        assert "generated_at" in data
        assert "total_videos" in data
        assert data["total_videos"] == 0
        assert isinstance(data["downloads"], list)

    def test_creates_parent_dirs(self, tmp_path: Path):
        """Manifest save creates parent directories."""
        path = tmp_path / "a" / "b" / "manifest.json"
        save_download_manifest([], path)
        assert path.exists()

    def test_incremental_run_merges_prior_asset_records(self, tmp_path: Path):
        path = tmp_path / "manifest.json"
        first = VideoDownloadSummary(
            video_id="abc12345678",
            results=[
                DownloadResult(
                    "abc12345678", "transcript", DownloadStatus.SUCCESS, path="/x/t.txt"
                ),
                DownloadResult("abc12345678", "audio", DownloadStatus.SUCCESS, path="/x/a.mp3"),
            ],
        )
        save_download_manifest([first], path)
        second = VideoDownloadSummary(
            video_id="abc12345678",
            results=[
                DownloadResult("abc12345678", "audio", DownloadStatus.FAILED, error="timeout")
            ],
        )
        save_download_manifest([second], path)

        loaded = load_download_manifest(path)
        assert len(loaded) == 1
        by_asset = {r.asset_type: r for r in loaded[0].results}
        assert by_asset["transcript"].status == DownloadStatus.SUCCESS
        assert by_asset["audio"].status == DownloadStatus.FAILED


# ---------------------------------------------------------------------------
# Real transcript download (network required)
# ---------------------------------------------------------------------------


@live_youtube
class TestRealTranscriptDownload:
    """Real transcript download tests using yt-dlp and youtube_transcript_api."""

    def test_download_transcript_real(self, tmp_path: Path):
        """Download a real transcript from a known Active Inference video."""
        result = download_transcript(KNOWN_VIDEO_ID, tmp_path, skip_existing=False)

        # Should succeed with either yt-dlp subtitles or the API fallback
        assert result.status == DownloadStatus.SUCCESS, (
            f"Transcript download failed for {KNOWN_VIDEO_ID}: {result.error}"
        )
        assert result.path is not None
        assert Path(result.path).exists()

        content = Path(result.path).read_text()
        assert len(content) > 50, "Transcript content too short to be real"

    def test_download_transcript_creates_txt(self, tmp_path: Path):
        """Real transcript creates a .txt file in transcripts/ subdir."""
        result = download_transcript(KNOWN_VIDEO_ID, tmp_path, skip_existing=False)
        if result.status == DownloadStatus.SUCCESS:
            transcript_dir = tmp_path / "transcripts"
            assert transcript_dir.exists()
            txt_files = list(transcript_dir.glob(f"{KNOWN_VIDEO_ID}*"))
            assert len(txt_files) >= 1

    def test_download_transcript_skip_after_first(self, tmp_path: Path):
        """Second download of same video should skip."""
        result1 = download_transcript(KNOWN_VIDEO_ID, tmp_path, skip_existing=False)
        if result1.status == DownloadStatus.SUCCESS:
            result2 = download_transcript(KNOWN_VIDEO_ID, tmp_path, skip_existing=True)
            assert result2.status == DownloadStatus.SKIPPED


class TestTranscriptDownloadOffline:
    """Exercise the real conversion path with only the external process replaced."""

    @pytest.fixture(params=[False, True], ids=["clean", "cleanup-error"])
    def cleanup_fails(self, monkeypatch, request):
        class FailingCleanup(TemporaryDirectory):
            def cleanup(self):
                super().cleanup()
                raise PermissionError("cannot clean staging directory")

        if request.param:
            monkeypatch.setattr(
                "journal_utilities.download.downloader.TemporaryDirectory", FailingCleanup
            )
        return request.param

    def test_download_transcript_ytdlp_success_branch(
        self, tmp_path, monkeypatch, caplog, cleanup_fails
    ):
        vid = KNOWN_VIDEO_ID
        root = tmp_path / "transcripts"
        root.mkdir()
        stale = root / f"{vid}.en.vtt"
        stale.write_text("old subtitle")
        destination = root / f"{vid}.txt"
        destination.write_text("previous transcript")

        def download(cmd, **kwargs):
            staging = Path(cmd[cmd.index("-o") + 1]).parent
            (staging / f"{vid}.en.vtt").write_text(
                "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n<v Speaker 0>Hello world</v>\n\n"
                "00:00:02.000 --> 00:00:04.000\nTesting subtitles\n",
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stderr="")

        monkeypatch.setattr(subprocess, "run", download)
        monkeypatch.setattr(
            "journal_utilities.download.downloader._download_transcript_api",
            lambda *a: pytest.fail("unexpected API fallback"),
        )
        result = download_transcript(vid, tmp_path, skip_existing=False)
        assert result.status == DownloadStatus.SUCCESS, result.error
        assert result.path == str(destination.resolve())
        assert destination.read_text() == "Hello world\nTesting subtitles"
        assert stale.read_text() == "old subtitle"
        assert ("cannot clean staging directory" in caplog.text) is cleanup_fails
        assert set(root.iterdir()) == {destination, stale}

    def test_vtt_refresh_replaces_existing_api_pair_with_the_same_cues(
        self, tmp_path, monkeypatch, caplog, cleanup_fails
    ):
        vid = KNOWN_VIDEO_ID
        root = tmp_path / "transcripts"
        root.mkdir()
        text = root / f"{vid}.txt"
        text.write_text("old transcript")
        structured = text.with_suffix(".json")
        structured.write_text('[{"text": "old transcript", "start": 0, "duration": 5}]')

        def download(cmd, **kwargs):
            staging = Path(cmd[cmd.index("-o") + 1]).parent
            (staging / f"{vid}.en.vtt").write_text(
                "\ufeffWEBVTT\nKind: captions\nLanguage: en\n\n"
                "NOTE ignored\n00:00.000 --> 00:01.000\ncomment\n\n"
                "untimed text\n\n"
                "cue-1\n00:01.125 --> 00:03.250 align:start position:0%\n"
                "<v Speaker>Hello</v>\n<c>world</c>\n\n"
                "invalid --> timing\nmalformed\n\n"
                "00:00:03.250 --> 00:00:04.250\nworld\n1984\n\n"
                "00:00:04.250 --> 00:00:05.250\n1984\n\n"
                "00:00:05.000 --> 00:00:06.000\n1984\nYes.\nYes.\n\n"
                "00:10:00.000 --> 00:10:01.000\nYes.\n",
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0, stderr="")

        monkeypatch.setattr(subprocess, "run", download)
        monkeypatch.setattr(
            "journal_utilities.download.downloader._download_transcript_api",
            lambda *a: pytest.fail("unexpected API fallback"),
        )
        result = download_transcript(vid, tmp_path, skip_existing=False)
        assert result.status == DownloadStatus.SUCCESS, result.error
        assert result.path == str(text.resolve())
        cues = json.loads(structured.read_text())
        assert ("cannot clean staging directory" in caplog.text) is cleanup_fails
        assert cues == [
            {"text": "Hello\nworld", "start": 1.125, "duration": 2.125},
            {"text": "1984", "start": 3.25, "duration": 1.0},
            {"text": "Yes.\nYes.", "start": 5.0, "duration": 1.0},
            {"text": "Yes.", "start": 600.0, "duration": 1.0},
        ]
        assert text.read_text() == "\n".join(cue["text"] for cue in cues)
        assert text.read_text() == "Hello\nworld\n1984\nYes.\nYes.\nYes."
        assert set(root.iterdir()) == {text, structured}

    @pytest.mark.parametrize("failure", ["blocked_json", "second_replace"])
    def test_vtt_publication_failure_preserves_both_destinations(
        self, tmp_path, monkeypatch, failure
    ):
        vid = KNOWN_VIDEO_ID
        text = tmp_path / f"{vid}.txt"
        text.write_bytes(b"previous\r\n")
        structured = text.with_suffix(".json")
        previous = b'[{"text": "previous", "start": 0, "duration": 1}]\n'
        if failure == "blocked_json":
            structured.mkdir()
        else:
            structured.write_bytes(previous)

        def download(cmd, **kwargs):
            staging = Path(cmd[cmd.index("-o") + 1]).parent
            (staging / f"{vid}.en.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nfresh\n")
            return subprocess.CompletedProcess(cmd, 0, stderr="")

        real_replace = os.replace

        def replace(src, dst):
            if Path(dst) == text:
                assert json.loads(structured.read_bytes())[0]["text"] == "fresh"
                raise PermissionError("cannot replace text")
            real_replace(src, dst)

        monkeypatch.setattr(subprocess, "run", download)
        monkeypatch.setattr(os, "replace", replace)
        result = _download_transcript_ytdlp(vid, tmp_path, ["en"])
        assert result.status == DownloadStatus.FAILED
        if failure == "blocked_json":
            assert "non-regular file" in result.error
            assert structured.is_dir()
        else:
            assert "cannot replace text" in result.error
            assert structured.read_bytes() == previous
        assert text.read_bytes() == b"previous\r\n"
        assert set(tmp_path.iterdir()) == {text, structured}

    @pytest.mark.parametrize(
        "status,fixture,error",
        [
            (1, None, "exited 1"),
            (1, "partial subtitle", "exited 1"),
            (0, None, "No subtitle files"),
            (0, "WEBVTT\n\n", "no transcript text"),
            (0, "<html>temporary error</html>", "no transcript text"),
            (0, "WEBVTT\n\nplain response\n", "no transcript text"),
            (0, "WEBVTT\n\nbad --> timing\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:00.000 --> 00:00:NaN\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:10.000 --> 00:05.000\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:00.000 --> 00:60.000\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:00.000-->00:01.000\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:00.000 junk --> 00:01.000\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:00.000 --> 00:01.000 junk\nerror\n", "no transcript text"),
            (0, "WEBVTT\n\n00:00.000 --> 00:01.000\n<c></c>\n", "no transcript text"),
            (None, "partial subtitle", "timed out"),
        ],
    )
    def test_failed_attempt_preserves_existing_files(
        self, tmp_path, monkeypatch, status, fixture, error
    ):
        vid = KNOWN_VIDEO_ID
        stale = tmp_path / f"{vid}.en.vtt"
        stale.write_text("OLD STALE CAPTION")
        destination = tmp_path / f"{vid}.txt"
        destination.write_text("original transcript")
        structured = destination.with_suffix(".json")
        previous = b'[{"text": "original transcript", "start": 0, "duration": 2}]\n'
        structured.write_bytes(previous)

        def download(cmd, **kwargs):
            if fixture is not None:
                staging = Path(cmd[cmd.index("-o") + 1]).parent
                (staging / f"{vid}.en.vtt").write_text(fixture)
            if status is None:
                raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
            return subprocess.CompletedProcess(cmd, status, stderr="download failed")

        monkeypatch.setattr(subprocess, "run", download)
        result = _download_transcript_ytdlp(vid, tmp_path, ["en"])
        assert result.status == DownloadStatus.FAILED
        assert error in result.error
        assert destination.read_text() == "original transcript"
        assert structured.read_bytes() == previous
        assert stale.read_text() == "OLD STALE CAPTION"
        assert set(tmp_path.iterdir()) == {destination, structured, stale}

    @pytest.mark.parametrize("available", [False, True])
    def test_api_fallback_publishes_only_nonempty_results(self, tmp_path, monkeypatch, available):
        import sys
        from types import SimpleNamespace

        vid = KNOWN_VIDEO_ID
        root = tmp_path / "transcripts"
        root.mkdir()
        destination = root / f"{vid}.txt"
        destination.write_text("original transcript")
        structured = destination.with_suffix(".json")
        previous = b'[{"text": "original transcript", "start": 0.0, "duration": 2.0}]'
        structured.write_bytes(previous)
        monkeypatch.setattr(
            subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stderr="")
        )
        snippets = [SimpleNamespace(text="current", start=1.0, duration=2.0)] if available else []
        api = SimpleNamespace(fetch=lambda *a, **kw: snippets)
        monkeypatch.setitem(
            sys.modules,
            "youtube_transcript_api",
            SimpleNamespace(YouTubeTranscriptApi=lambda **kw: api),
        )
        result = download_transcript(vid, tmp_path, skip_existing=False)
        if available:
            assert result.status == DownloadStatus.SUCCESS
            assert destination.read_text() == "current"
            assert json.loads(structured.read_text()) == [vars(snippets[0])]
        else:
            assert result.status == DownloadStatus.FAILED
            assert "returned no text" in result.error
            assert destination.read_text() == "original transcript"
            assert structured.read_bytes() == previous
        assert set(root.iterdir()) == {destination, structured}

    def test_incomplete_rollback_reports_backup_and_stops_fallback(
        self, tmp_path, monkeypatch, caplog, cleanup_fails
    ):
        root = tmp_path / "transcripts"
        root.mkdir()
        text = root / f"{KNOWN_VIDEO_ID}.txt"
        structured = text.with_suffix(".json")
        text.write_bytes(b"old\r\n")
        previous = b'[{"text":"old","start":0,"duration":1}]\n'
        structured.write_bytes(previous)
        real_replace = os.replace

        def replace(src, dst):
            if Path(dst) == text:
                raise PermissionError("cannot publish transcript")
            if Path(dst) == structured and Path(src).suffix == ".bak":
                raise PermissionError("cannot restore sidecar")
            real_replace(src, dst)

        def download(cmd, **kwargs):
            staging = Path(cmd[cmd.index("-o") + 1]).parent
            (staging / f"{KNOWN_VIDEO_ID}.en.vtt").write_text(
                "WEBVTT\n\n00:00.000 --> 00:01.000\nnew\n", encoding="utf-8"
            )
            return subprocess.CompletedProcess(cmd, 0, stderr="")

        monkeypatch.setattr(os, "replace", replace)
        monkeypatch.setattr(subprocess, "run", download)
        monkeypatch.setattr(
            "journal_utilities.download.downloader._download_transcript_api",
            lambda *a: pytest.fail("must not overwrite a partially restored transcript"),
        )
        result = download_transcript(KNOWN_VIDEO_ID, tmp_path, skip_existing=False)
        assert result.status == DownloadStatus.FAILED
        (backup,) = root.glob("*.bak")
        assert backup.read_bytes() == previous
        if cleanup_fails:
            assert "cannot clean staging directory" in caplog.text
        assert "cannot restore sidecar" in result.error
        assert str(backup) in result.error and str(backup) in caplog.text
        assert text.read_bytes() == b"old\r\n"
        assert json.loads(structured.read_text())[0]["text"] == "new"
        assert set(root.iterdir()) == {text, structured, backup}

    @pytest.mark.parametrize("failure", ["directory", "second_replace", "no_previous_json"])
    def test_api_publication_failure_preserves_both_destinations(
        self, tmp_path, monkeypatch, failure
    ):
        import sys
        from types import SimpleNamespace

        root = tmp_path / "transcripts"
        root.mkdir()
        text = root / f"{KNOWN_VIDEO_ID}.txt"
        structured = text.with_suffix(".json")
        previous = b'[{"text": "old", "start": 0, "duration": 1}]\n'
        if failure != "no_previous_json":
            structured.write_bytes(previous)
        if failure == "directory":
            text.mkdir()
        else:
            text.write_bytes(b"old\r\n")
        original = set(root.iterdir())
        published = []
        real_replace = os.replace

        def replace(src, dst):
            if Path(dst) == text:
                raise PermissionError("cannot replace transcript")
            real_replace(src, dst)
            published.append(Path(dst))

        monkeypatch.setattr(os, "replace", replace)
        monkeypatch.setattr(
            subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stderr="")
        )
        snippets = [SimpleNamespace(text="new", start=1.0, duration=2.0)]
        api = SimpleNamespace(fetch=lambda *a, **kw: snippets)
        monkeypatch.setitem(
            sys.modules,
            "youtube_transcript_api",
            SimpleNamespace(YouTubeTranscriptApi=lambda **kw: api),
        )
        result = download_transcript(KNOWN_VIDEO_ID, tmp_path, skip_existing=False)
        assert result.status == DownloadStatus.FAILED
        if failure == "directory":
            assert text.is_dir() and not published
        else:
            assert structured in published
            assert text.read_bytes() == b"old\r\n"
        if failure != "no_previous_json":
            assert structured.read_bytes() == previous
        assert set(root.iterdir()) == original

    def test_pick_transcript_vtt_prefers_manual(self, tmp_path: Path):
        """_pick_transcript_vtt deterministically prefers manual over auto subs."""
        from journal_utilities.download.downloader import _pick_transcript_vtt

        auto = tmp_path / f"{KNOWN_VIDEO_ID}.en.auto.vtt"
        manual = tmp_path / f"{KNOWN_VIDEO_ID}.en.vtt"
        auto.touch()
        manual.touch()
        assert _pick_transcript_vtt([auto, manual]) == manual
        assert _pick_transcript_vtt([manual, auto]) == manual  # order-independent

    def test_download_transcript_invalid_id(self, tmp_path: Path):
        """Invalid video ID returns FAILED."""
        result = download_transcript("INVALID_ID_X", tmp_path, skip_existing=False)
        assert result.status == DownloadStatus.FAILED


# ---------------------------------------------------------------------------
# Real audio download (network required)
# ---------------------------------------------------------------------------


@live_youtube
class TestRealAudioDownload:
    """Real audio download tests using yt-dlp (mocked for stability)."""

    def test_download_audio_mp3(self, tmp_path: Path):
        """Download audio as MP3 (mocked success)."""
        with patch("journal_utilities.download.downloader.subprocess.run") as mock_run:
            # Mock successful execution
            mock_run.return_value.returncode = 0

            # Create a dummy file to simulate download in the correct 'audio' subdirectory
            audio_dir = tmp_path / "audio"
            audio_dir.mkdir()
            expected_file = audio_dir / f"{KNOWN_VIDEO_ID}.mp3"
            expected_file.write_bytes(b"fake audio data")  # non-empty, like a real download

            result = download_audio(
                KNOWN_VIDEO_ID, tmp_path, audio_format="mp3", skip_existing=False
            )

            assert result.status == DownloadStatus.SUCCESS
            assert result.path == str(expected_file)
            assert mock_run.called

    def test_download_audio_skip_after_first(self, tmp_path: Path):
        """Second download of same audio should skip."""
        with patch("journal_utilities.download.downloader.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0

            # Create dummy file
            audio_dir = tmp_path / "audio"
            audio_dir.mkdir(exist_ok=True)
            expected_file = audio_dir / f"{KNOWN_VIDEO_ID}.mp3"
            expected_file.write_bytes(b"fake audio data")

            # First download (mocked success)
            download_audio(KNOWN_VIDEO_ID, tmp_path, audio_format="mp3", skip_existing=False)

            # Second download (should skip)
            result2 = download_audio(
                KNOWN_VIDEO_ID, tmp_path, audio_format="mp3", skip_existing=True
            )
            assert result2.status == DownloadStatus.SKIPPED


# ---------------------------------------------------------------------------
# Real combined download (network required)
# ---------------------------------------------------------------------------


@live_youtube
class TestRealDownloadAll:
    """Real download_all coordinator tests."""

    def test_download_transcript_and_audio(self, tmp_path: Path):
        """Download both transcript and audio for a real video."""
        summary = download_all(
            video_id=KNOWN_VIDEO_ID,
            output_dir=tmp_path,
            transcripts=True,
            audio=True,
            video=False,  # Focus on transcript + audio per user request
            audio_format="mp3",
            skip_existing=False,
        )

        assert summary.video_id == KNOWN_VIDEO_ID
        assert len(summary.results) == 2

        # At least one should succeed
        statuses = [r.status for r in summary.results]
        assert DownloadStatus.SUCCESS in statuses, (
            f"Expected at least one success, got: {[(r.asset_type, r.status, r.error) for r in summary.results]}"
        )

    def test_download_transcripts_only(self, tmp_path: Path):
        """Download only transcript."""
        summary = download_all(
            video_id=KNOWN_VIDEO_ID,
            output_dir=tmp_path,
            transcripts=True,
            audio=False,
            video=False,
            skip_existing=False,
        )

        assert len(summary.results) == 1
        assert summary.results[0].asset_type == "transcript"
