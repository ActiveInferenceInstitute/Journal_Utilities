"""Tests for scripts/transcribe_worklist.py (no GPU, no network)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from transcribe_worklist import SRC_PREFIX, build_worklist, write_journal_transcript


def _make_item(
    root: Path, rel: str, vids: list[str], transcript: bool = False, date: str = "", dup: str = ""
) -> None:
    item = root / SRC_PREFIX / rel
    item.mkdir(parents=True)
    meta = {
        "series": rel.split("/")[0],
        "item": rel.split("/")[-1],
        "parts": [{"video_id": v} for v in vids],
    }
    if date:
        meta["date"] = date
    if dup:
        meta["duplicate_of"] = dup
    (item / "metadata.json").write_text(json.dumps(meta))
    if transcript:
        (item / "transcript.txt").write_text("existing")


class TestBuildWorklist:
    def test_selects_only_missing_past_items(self, tmp_path):
        _make_item(tmp_path, "A/needs_it", ["vid00000001"])
        _make_item(tmp_path, "A/has_transcript", ["vid00000002"], transcript=True)
        _make_item(tmp_path, "A/future", ["vid00000003"], date="2199-01-01")
        _make_item(tmp_path, "Other/dup", ["vid00000001"], dup="A/needs_it")
        work = build_worklist(tmp_path)
        assert [w["rel"] for w in work] == ["A/needs_it"]
        assert work[0]["vids"] == ["vid00000001"]

    def test_private_registry_private_video_ids_schema(self, tmp_path):
        _make_item(tmp_path, "A/all_private", ["vidprivate1"])
        (tmp_path / SRC_PREFIX / "private_videos.json").write_text(
            json.dumps({"private_video_ids": ["vidprivate1"]})
        )
        excluded = []
        work = build_worklist(tmp_path, excluded)
        assert work == []
        assert excluded == ["A/all_private"]

    def test_private_unlisted_never_transcribed(self, tmp_path):
        _make_item(tmp_path, "A/empty_parts", [])
        _make_item(tmp_path, "A/all_private", ["vidprivate1"])
        _make_item(tmp_path, "A/mixed", ["vidprivate1", "vid00000001"])
        (tmp_path / SRC_PREFIX / "private_videos.json").write_text(
            json.dumps({"videos": [{"video_id": "vidprivate1"}]})
        )
        excluded = []
        work = build_worklist(tmp_path, excluded)
        assert [w["rel"] for w in work] == ["A/mixed"]
        assert work[0]["vids"] == ["vid00000001"]
        assert excluded == ["A/all_private", "A/empty_parts"]

    def test_runtime_registry_via_private_videos_path_is_consulted(self, tmp_path, monkeypatch):
        _make_item(tmp_path, "A/runtime_private", ["vidprivate2"])
        runtime = tmp_path / "runtime" / "private_videos.json"
        runtime.parent.mkdir()
        runtime.write_text(json.dumps({"private_video_ids": ["vidprivate2"]}))
        monkeypatch.setenv("PRIVATE_VIDEOS_PATH", str(runtime))
        excluded = []
        assert build_worklist(tmp_path, excluded) == []
        assert excluded == ["A/runtime_private"]

    def test_resolver_unions_runtime_and_legacy_journal_registries(self, tmp_path, monkeypatch):
        _make_item(tmp_path, "A/legacy_private", ["vidprivate1"])
        _make_item(tmp_path, "A/runtime_private", ["vidprivate2"])
        _make_item(tmp_path, "A/public", ["vidpublic01"])
        (tmp_path / SRC_PREFIX / "private_videos.json").write_text(
            json.dumps({"videos": [{"video_id": "vidprivate1"}]})
        )
        runtime = tmp_path / "runtime" / "private_videos.json"
        runtime.parent.mkdir()
        runtime.write_text(json.dumps({"private_video_ids": ["vidprivate2"]}))
        monkeypatch.setenv("PRIVATE_VIDEOS_PATH", str(runtime))
        excluded = []
        work = build_worklist(tmp_path, excluded)
        assert [w["rel"] for w in work] == ["A/public"]
        assert excluded == ["A/legacy_private", "A/runtime_private"]


class TestWriteJournalTranscript:
    def _cache(self, out_dir: Path, vid: str, text: str) -> None:
        (out_dir / f"{vid}.simple.txt").write_text(text)
        (out_dir / f"{vid}.simple.json").write_text(
            json.dumps([{"speaker": "SPEAKER_00", "text": text}])
        )

    def test_single_part_plain(self, tmp_path):
        item, out = tmp_path / "item", tmp_path / "out"
        item.mkdir(), out.mkdir()
        self._cache(out, "vid00000001", "SPEAKER_00:\nhello")
        write_journal_transcript(item, ["vid00000001"], out)
        assert (item / "transcript.txt").read_text() == "SPEAKER_00:\nhello\n"
        assert json.loads((item / "transcript.json").read_text())[0]["video_id"] == "vid00000001"

    def test_multi_part_sections(self, tmp_path):
        item, out = tmp_path / "item", tmp_path / "out"
        item.mkdir(), out.mkdir()
        self._cache(out, "vidaaaaaaaa", "part one")
        self._cache(out, "vidbbbbbbbb", "part two")
        write_journal_transcript(item, ["vidaaaaaaaa", "vidbbbbbbbb"], out)
        text = (item / "transcript.txt").read_text()
        assert "## vidaaaaaaaa" in text and "## vidbbbbbbbb" in text
        assert len(json.loads((item / "transcript.json").read_text())) == 2


def _offline(journal, cache, *args):
    """Run the real command with local synthetic files and no engine credentials."""
    import os

    return subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts/transcribe_worklist.py"),
            "--journal",
            str(journal),
            "--work-dir",
            str(cache),
            "--cached-only",
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": os.environ["PATH"]},
    )


def test_offline_replay_validates_pairs_and_resumes(tmp_path):
    _make_item(tmp_path, "A/session", ["vid00000001", "vid00000002"])
    item = tmp_path / SRC_PREFIX / "A/session"
    cache = tmp_path / "cache"
    cache.mkdir()
    for index in (1, 2):
        base = cache / f"vid0000000{index}.simple"
        Path(f"{base}.txt").write_text(f"SPEAKER_00:\npart {index}")
        Path(f"{base}.json").write_text(
            json.dumps([{"speaker": "SPEAKER_00", "start": 0, "end": 1, "text": f" part {index}"}])
        )
    before = {p.name: p.read_bytes() for p in cache.iterdir()}
    plan = _offline(tmp_path, cache)
    assert plan.returncode == 0 and "2 cached" in plan.stdout
    assert not (item / "transcript.txt").exists()
    run = _offline(tmp_path, cache, "--run")
    assert run.returncode == 0, run.stderr
    assert (item / "transcript.txt").read_text().endswith("SPEAKER_00:\npart 2\n")
    parts = json.loads((item / "transcript.json").read_text())
    assert [p["video_id"] for p in parts] == ["vid00000001", "vid00000002"]
    again = _offline(tmp_path, cache, "--run")
    assert again.returncode == 0 and "0 items" in again.stdout
    assert before == {p.name: p.read_bytes() for p in cache.iterdir()}


def test_inconsistent_part_never_marks_an_item_complete(tmp_path):
    import pytest

    item = tmp_path / "item"
    item.mkdir()
    cache = tmp_path / "cache"
    cache.mkdir()
    for vid in ("vid00000001", "vid00000002"):
        (cache / f"{vid}.simple.txt").write_text("hello")
        (cache / f"{vid}.simple.json").write_text('[{"text":"hello"}]')
    bad = cache / "vid00000002.simple.json"
    for raw in (
        "[]",
        "{}",
        "[null]",
        '[{"text":"different"}]',
        '[{"text":"hello","start":2,"end":1}]',
        '[{"text":"hello","start":0,"end":NaN}]',
        '[{"text":"hello","speaker":3}]',
    ):
        bad.write_text(raw)
        with pytest.raises(ValueError):
            write_journal_transcript(item, ["vid00000001", "vid00000002"], cache)
        assert not list(item.iterdir())


def test_partial_cache_is_a_reported_failure_without_overwriting(tmp_path):
    _make_item(tmp_path, "A/session", ["vid00000001"])
    cache = tmp_path / "cache"
    cache.mkdir()
    text = cache / "vid00000001.simple.txt"
    text.write_text("private transcript contents")
    run = _offline(tmp_path, cache, "--run")
    assert run.returncode == 1 and "0 cached" in run.stdout
    assert "vid00000001" in run.stderr
    assert text.read_text() not in run.stdout + run.stderr
    assert not list((tmp_path / SRC_PREFIX / "A/session").glob("transcript.*"))
    assert list(cache.iterdir()) == [text]


def test_install_resumes_only_an_identical_json_sidecar(tmp_path):
    import pytest

    item, cache = tmp_path / "item", tmp_path / "cache"
    item.mkdir()
    cache.mkdir()
    vid = "vid00000001"
    (cache / f"{vid}.simple.txt").write_text("hello")
    (cache / f"{vid}.simple.json").write_text('[{"text": "hello"}]')
    data, text = item / "transcript.json", item / "transcript.txt"
    data.write_text("independent edit")
    with pytest.raises(ValueError, match="differs"):
        write_journal_transcript(item, [vid], cache)
    assert data.read_text() == "independent edit" and not text.exists()
    data.write_text(json.dumps([{"video_id": vid, "segments": [{"text": "hello"}]}]))
    write_journal_transcript(item, [vid], cache)
    assert text.read_text() == "hello\n"
    text.write_text("reviewed text")
    with pytest.raises(FileExistsError):
        write_journal_transcript(item, [vid], cache)
    assert text.read_text() == "reviewed text"


def test_rejects_non_regular_or_repeated_inputs(tmp_path):
    import pytest

    item, cache = tmp_path / "item", tmp_path / "cache"
    item.mkdir()
    cache.mkdir()
    vid = "vid00000001"
    plain = cache / f"{vid}.simple.txt"
    data = cache / f"{vid}.simple.json"
    original = tmp_path / "real.txt"
    original.write_text("hello")
    plain.symlink_to(original)
    data.write_text('[{"text":"hello"}]')
    with pytest.raises(ValueError, match="regular files"):
        write_journal_transcript(item, [vid], cache)
    plain.unlink()
    plain.write_text("hello")
    for vids in ([], [vid, vid]):
        with pytest.raises(ValueError, match="distinct"):
            write_journal_transcript(item, vids, cache)
    assert not list(item.iterdir())
    assert original.read_text() == "hello"


def test_download_wav_uses_browser_headers_timeout_and_cache(tmp_path, monkeypatch):
    from transcribe_worklist import download_wav

    calls = []

    def download(cmd, *, check, timeout=None):
        calls.append(cmd)
        assert check and timeout == 600
        assert "Mozilla/" in cmd[cmd.index("--user-agent") + 1]
        assert "--cookies" not in cmd and "--cookies-from-browser" not in cmd
        assert cmd[-2:] == ["--", "https://www.youtube.com/watch?v=vid00000001"]
        Path(cmd[cmd.index("-o") + 1].replace("%(ext)s", "wav")).write_bytes(b"sample")

    monkeypatch.setattr(subprocess, "run", download)
    wav = download_wav("vid00000001", tmp_path)
    assert wav.read_bytes() == b"sample"
    assert download_wav("vid00000001", tmp_path) == wav
    assert len(calls) == 1


@pytest.mark.parametrize("failure", ["timeout", "alignment"])
def test_worklist_reports_item_failure_and_continues(tmp_path, monkeypatch, caplog, failure):
    import transcribe_worklist as worklist

    _make_item(tmp_path, "A/failed", ["vid00000001"])
    _make_item(tmp_path, "B/cached", ["vid00000002"])
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "vid00000002.simple.txt").write_text("original")
    (cache / "vid00000002.simple.json").write_text('[{"text": "original"}]')

    def download(cmd, *, check, timeout):
        Path(cmd[cmd.index("-o") + 1].replace("%(ext)s", "wav")).write_bytes(b"sample")
        if failure == "timeout":
            raise subprocess.TimeoutExpired(cmd, timeout)

    class Backend:
        def __init__(self, *args):
            pass

        def transcribe(self, *args):
            raise IndexError("alignment failed")

    monkeypatch.setattr("dotenv.load_dotenv", lambda path: None)
    monkeypatch.setattr(subprocess, "run", download)
    monkeypatch.setattr(
        "journal_utilities.transcribe.speaker_backend.SpeakerTranscriptionBackend", Backend
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "worklist",
            "--journal",
            str(tmp_path),
            "--work-dir",
            str(cache),
            "--diarization-model",
            str(tmp_path),
            "--run",
        ],
    )
    assert worklist.main() == 1
    if failure == "timeout":
        assert "audio download failed" in caplog.text
        assert not list((cache / "wav").iterdir())
    else:
        assert "alignment failed" in caplog.text
    assert not list((tmp_path / SRC_PREFIX / "A/failed").glob("transcript.*"))
    assert (tmp_path / SRC_PREFIX / "B/cached/transcript.txt").read_text() == "original\n"
