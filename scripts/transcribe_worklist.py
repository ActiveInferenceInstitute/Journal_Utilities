#!/usr/bin/env python3
"""
Transcribe missing journal items with WhisperX + speaker diarization —
journal-driven, no database.

The worklist is derived from the journal repo exactly like
transcription_status.py: an item needs transcription when it lacks
transcript.txt (future-dated/scheduled items are skipped). For each part
video: download a WAV (cookie-free yt-dlp), transcribe + diarize with the
existing TranscriptionService, then write speaker-labeled transcript.txt
(and transcript.json) into the journal item — "## <video_id>" sections for
multi-part items. Speaker labels are SPEAKER_NN; mapping them to names
remains the human step (edit the journal file directly — it is canonical).

Reuse validated per-video outputs under --work-dir. Add --cached-only to
replay complete items without credentials, network access or a model load.

Usage:
    python scripts/transcribe_worklist.py                 # dry run: show plan
    python scripts/transcribe_worklist.py --run           # transcribe everything
    python scripts/transcribe_worklist.py --run --max-videos 2
"""

import argparse
import json
import logging
import math
import subprocess
import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

from dotenv import load_dotenv  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("transcribe_worklist")

SRC_PREFIX = "data/video/activeinferenceinstitute"


def load_private_ids(journal: Path) -> set[str]:
    """Video ids registered as private/unlisted — excluded from transcription."""
    path = journal / SRC_PREFIX / "private_videos.json"
    if not path.exists():
        return set()
    videos = json.loads(path.read_text(encoding="utf-8")).get("videos", [])
    return {v["video_id"] for v in videos if v.get("video_id")}


def build_worklist(journal: Path, excluded: list = None) -> list[dict]:
    """Items lacking transcript.txt (excluding duplicates and future streams).

    Private/unlisted content is never transcribed: video ids registered in
    private_videos.json are dropped, and items left with no public video are
    appended to ``excluded``.
    """
    from transcription_status import item_status

    excluded = excluded if excluded is not None else []
    private_ids = load_private_ids(journal)
    today = date.today().isoformat()
    work = []
    for meta_path in sorted((journal / SRC_PREFIX).rglob("metadata.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("duplicate_of"):
            continue
        if item_status(meta_path.parent) != "missing":
            continue
        dates = [meta.get("date", "")] + [p.get("date", "") for p in meta.get("parts", [])]
        if max(filter(None, dates), default="") > today:
            continue  # scheduled — nothing to transcribe yet
        rel = str(meta_path.parent.relative_to(journal / SRC_PREFIX))
        vids = [
            p["video_id"]
            for p in meta.get("parts", [])
            if p.get("video_id") and p["video_id"] not in private_ids
        ]
        if vids:
            work.append({"rel": rel, "dir": meta_path.parent, "vids": vids})
        else:
            excluded.append(rel)
    return work


def download_wav(vid: str, wav_dir: Path) -> Path:
    wav = wav_dir / f"{vid}.wav"
    if wav.exists():
        logger.info("wav cached: %s", wav.name)
        return wav
    logger.info("downloading audio: %s", vid)
    subprocess.run(
        [
            "yt-dlp",
            "-x",
            "--audio-format",
            "wav",
            "-o",
            str(wav_dir / f"{vid}.%(ext)s"),
            "--",
            f"https://www.youtube.com/watch?v={vid}",
        ],
        check=True,
    )
    if not wav.exists():
        raise FileNotFoundError(f"yt-dlp did not produce {wav}")
    return wav


def cached_part(root: Path, vid: str) -> tuple[str, list[dict]] | None:
    """Distinguish a missing pair from a partial or inconsistent recording."""
    plain = root / f"{vid}.simple.txt"
    data = root / f"{vid}.simple.json"
    if plain.is_symlink() or data.is_symlink():
        raise ValueError(f"{vid}: cache files must be regular files")
    if not plain.exists() and not data.exists():
        return None
    if not plain.is_file() or not data.is_file():
        raise ValueError(f"{vid}: incomplete text and segment pair")
    text = plain.read_text(encoding="utf-8").strip()
    segments = json.loads(data.read_text(encoding="utf-8"))
    if not text or not isinstance(segments, list) or not segments:
        raise ValueError(f"{vid}: expected nonempty text and segments")
    lines = []
    for segment in segments:
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
            raise ValueError(f"{vid}: invalid segment text")
        if "speaker" in segment and not isinstance(segment["speaker"], str):
            raise ValueError(f"{vid}: invalid speaker label")
        if "start" in segment or "end" in segment:
            times = segment.get("start"), segment.get("end")
            if not all(type(t) in (int, float) and math.isfinite(t) for t in times) or not (
                0 <= times[0] <= times[1]
            ):
                raise ValueError(f"{vid}: invalid segment timing")
        lines.append(segment["text"].strip())
    # Some historical caches contain plain text without speaker headers.
    from journal_utilities.transcribe.transcribe import TranscriptionService

    labelled = TranscriptionService.output_text(segments)
    if text.split() not in (labelled.split(), " ".join(lines).split()):
        raise ValueError(f"{vid}: text and segments disagree")
    return text, segments


def write_journal_transcript(item_dir: Path, vids: list[str], out_dir: Path) -> None:
    """Verify every part before publishing transcript.txt as the completion marker."""
    if not vids or len(vids) != len(set(vids)):
        raise ValueError("Expected a nonempty list of distinct video IDs")
    sections, seg_blocks = [], []
    for vid in vids:
        pair = cached_part(out_dir, vid)
        if pair is None:
            raise ValueError(f"{vid}: missing transcription cache")
        txt, segments = pair
        sections.append(txt if len(vids) == 1 else f"## {vid}\n\n{txt}")
        seg_blocks.append({"video_id": vid, "segments": segments})
    document = json.dumps(seg_blocks, ensure_ascii=False, allow_nan=False)
    text_path, json_path = item_dir / "transcript.txt", item_dir / "transcript.json"
    if text_path.exists() or text_path.is_symlink():
        raise FileExistsError(text_path)
    # Stage both files locally. Installing via a link cannot overwrite an
    # existing file. A retry can finish after interruption between the links.
    with TemporaryDirectory(dir=item_dir) as directory:
        staged = Path(directory)
        (staged / "segments").write_text(document, encoding="utf-8")
        (staged / "text").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
        try:
            json_path.hardlink_to(staged / "segments")
        except FileExistsError:
            if json_path.is_symlink() or json_path.read_bytes() != document.encode():
                raise ValueError(
                    "Existing transcript.json differs from the validated cache"
                ) from None
        text_path.hardlink_to(staged / "text")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--journal", type=Path, default=REPO.parent / "ActiveInferenceJournal")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=REPO / "data/output/whisperx",
        help="cache for WAVs and per-video WhisperX outputs",
    )
    parser.add_argument("--run", action="store_true", help="transcribe (default: dry-run plan)")
    parser.add_argument(
        "--cached-only",
        action="store_true",
        help="use verified local pairs only, without downloads or model initialization",
    )
    parser.add_argument("--max-videos", type=int, default=0, help="bound this run")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--batch-size", type=int, default=48)
    parser.add_argument(
        "--compute-type", default="float16", help="float16, or int8 if low on GPU memory"
    )
    args = parser.parse_args()

    excluded: list = []
    worklist = build_worklist(args.journal, excluded)
    total_vids = sum(len(w["vids"]) for w in worklist)
    print(f"worklist: {len(worklist)} items / {total_vids} videos")
    ready: set[str] = set()
    blocked: set[str] = set()
    for w in worklist:
        for vid in w["vids"]:
            try:
                if cached_part(args.work_dir, vid) is not None:
                    ready.add(vid)
                elif args.cached_only:
                    raise ValueError("missing cache")
            except (OSError, ValueError, OverflowError) as exc:
                logger.error("cache unavailable for %s: %s", vid, exc)
                blocked.add(vid)
        cached = sum(v in ready for v in w["vids"])
        print(f"  {w['rel']}  ({len(w['vids'])} video(s), {cached} cached)")
    if excluded:
        print(f"excluded ({len(excluded)} items — private/unlisted, no transcription by policy):")
        for rel in excluded:
            print(f"  {rel}")
    if not args.run:
        print("\ndry run — pass --run to transcribe")
        return int(bool(blocked))
    if not worklist:
        return 0
    if args.cached_only or all((ready | blocked).issuperset(w["vids"]) for w in worklist):
        failed = bool(blocked)
        for item in worklist:
            if blocked.intersection(item["vids"]):
                continue
            try:
                write_journal_transcript(item["dir"], item["vids"], args.work_dir)
            except (OSError, ValueError, OverflowError) as exc:
                logger.error("could not assemble %s: %s", item["rel"], exc)
                failed = True
        return int(failed)

    import os

    load_dotenv(REPO / ".env")

    hf_token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_TOKEN")
    if not hf_token:
        logger.error("HF_TOKEN/HUGGINGFACE_TOKEN missing from .env — required for diarization")
        return 1

    args.work_dir.mkdir(parents=True, exist_ok=True)
    wav_dir = args.work_dir / "wav"
    wav_dir.mkdir(exist_ok=True)

    # ctranslate2 dlopens cuDNN by soname; pip-installed nvidia wheels are not
    # on the loader path, so preload them (RTLD_GLOBAL) or the whisper encoder
    # aborts with "Unable to load libcudnn_cnn.so.9".
    import ctypes
    import site

    for sp in site.getsitepackages():
        for pattern in ("nvidia/cublas/lib/libcublas*.so*", "nvidia/cudnn/lib/libcudnn*.so.9"):
            for lib in sorted(Path(sp).glob(pattern)):
                try:
                    ctypes.CDLL(str(lib), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass

    # Heavy import deferred so dry runs work without GPU deps loaded.
    from journal_utilities.transcribe.transcribe import TranscriptionService

    service = None  # lazy: skip model load when everything needed is cached
    done = 0
    failed = bool(blocked)
    for item in worklist:
        if blocked.intersection(item["vids"]):
            continue
        try:
            for vid in item["vids"]:
                if vid in ready:
                    logger.info("transcript cached: %s", vid)
                    continue
                if args.max_videos and done >= args.max_videos:
                    print(f"\nreached --max-videos={args.max_videos}; run again to continue")
                    return int(failed)
                wav = download_wav(vid, wav_dir)
                if service is None:
                    logger.info("loading WhisperX models (%s, %s)", args.device, args.compute_type)
                    service = TranscriptionService(
                        hf_token, args.device, args.batch_size, args.compute_type
                    )
                logger.info("transcribing %s (%s)", vid, item["rel"])
                service.transcribe(str(args.work_dir), str(wav))
                done += 1
            write_journal_transcript(item["dir"], item["vids"], args.work_dir)
            ready.update(item["vids"])
            logger.info("journal transcript written: %s", item["rel"])
        except subprocess.CalledProcessError as exc:
            failed = True
            logger.error("audio download failed for %s: %s — skipping item", item["rel"], exc)
        except (OSError, RuntimeError, ValueError, OverflowError) as exc:
            failed = True
            logger.error("transcription failed for %s: %s — skipping item", item["rel"], exc)

    if failed:
        logger.error("Some items failed. Check the worklist and cache before resuming.")
        return 1
    print("\ndone — review the journal diff, then commit. Remember:")
    print("  1. speaker labels are SPEAKER_NN; map to names by editing the journal files")
    print("  2. regenerate indexes + validate before committing (see SCHEMA.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
