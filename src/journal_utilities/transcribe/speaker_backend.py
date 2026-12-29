"""Local batched ASR, English CTC forced alignment and speaker diarization."""

from __future__ import annotations

import re
import subprocess
import sys
import weakref
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import PackageNotFoundError, distribution
from multiprocessing import get_context
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import torch
    from numpy.typing import NDArray

SAMPLE_RATE = 16_000
COMMUNITY_MODEL = "pyannote/speaker-diarization-community-1"


def _read_audio(path: Path) -> NDArray[np.float32]:
    import numpy as np

    try:
        decoded = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-threads",
                "1",
                "-i",
                str(path),
                "-vn",
                "-f",
                "f32le",
                "-ac",
                "1",
                "-ar",
                str(SAMPLE_RATE),
                "-",
            ],
            check=True,
            stdout=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"FFmpeg could not decode {path}") from error
    if not decoded.stdout:
        raise RuntimeError(f"No audio samples decoded from {path}")
    return np.frombuffer(decoded.stdout, dtype="<f4").copy()


class _Recognizer:
    def __init__(self, device: str, compute_type: str, model_name: str = "large-v3") -> None:
        from faster_whisper import BatchedInferencePipeline, WhisperModel

        backend, _, index = device.partition(":")
        if backend == "cuda" and sys.platform == "linux":
            from ctypes import CDLL, RTLD_GLOBAL

            # The official cu126 PyTorch wheel supplies this soname as a
            # dependency. CTranslate2 looks it up with dlopen.
            try:
                package = distribution("nvidia-cublas-cu12")
            except PackageNotFoundError:
                pass  # Allow CUDA supplied by the host loader.
            else:
                CDLL(
                    str(package.locate_file("nvidia/cublas/lib/libcublas.so.12")), mode=RTLD_GLOBAL
                )
        self.pipeline = BatchedInferencePipeline(
            WhisperModel(
                model_name, device=backend, device_index=int(index or 0), compute_type=compute_type
            )
        )

    def transcribe(self, path: Path, batch_size: int) -> list[dict[str, Any]]:
        segments, _ = self.pipeline.transcribe(
            _read_audio(path), language="en", batch_size=batch_size
        )
        return [
            {"start": segment.start, "end": segment.end, "text": segment.text}
            for segment in segments
        ]


_worker_recognizer: _Recognizer | None = None


def _start_recognizer(device: str, compute_type: str, model_name: str) -> None:
    global _worker_recognizer
    _worker_recognizer = _Recognizer(device, compute_type, model_name)


def _recognize_in_worker(path: Path, batch_size: int) -> list[dict[str, Any]]:
    assert _worker_recognizer is not None
    return _worker_recognizer.transcribe(path, batch_size)


def _add_speaker(item: dict[str, Any], turns: list[tuple[float, float, str]]) -> None:
    if "start" not in item or "end" not in item:
        return
    overlaps: dict[str, float] = defaultdict(float)
    for start, end, speaker in turns:
        overlap = min(end, item["end"]) - max(start, item["start"])
        if overlap > 0:
            overlaps[speaker] += overlap
        if start >= item["end"]:
            break
    if overlaps:
        item["speaker"] = max(overlaps, key=lambda speaker: (overlaps[speaker], speaker))


def _split_speaker_turns(segment: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep the original text and expose aligned speaker changes in derived files."""
    words = segment["words"]
    first_speaker = next((word["speaker"] for word in words if "speaker" in word), None)
    if first_speaker is None:
        return [segment]

    starts = [(0, first_speaker)]
    for index, word in enumerate(words):
        speaker = word.get("speaker")
        if speaker is not None and speaker != starts[-1][1]:
            starts.append((index, speaker))
    if len(starts) == 1:
        return [segment]

    text = segment["text"]
    positions = [match.start() for match in re.finditer(r"\S+", text)]
    if len(positions) != len(words):
        raise ValueError("Speaker alignment word count does not match segment text")
    positions[0] = 0
    positions.append(len(text))
    segments = []
    for (begin, speaker), (end, _) in zip(starts, [*starts[1:], (len(words), None)], strict=True):
        run = words[begin:end]
        turn = {
            **segment,
            "speaker": speaker,
            "text": text[positions[begin] : positions[end]],
            "words": run,
        }
        # A speaker can have only unaligned tokens. Keep the segment's
        # original bounds (if supplied) without inventing word timings.
        timed = [word for word in run if "start" in word and "end" in word]
        if timed:
            turn.update(start=timed[0]["start"], end=timed[-1]["end"])
        segments.append(turn)
    return segments


class SpeakerTranscriptionBackend:
    def __init__(
        self,
        token: str | None,
        device: str,
        compute_type: str,
        diarization_model: Path | None = None,
        *,
        model_name: str = "large-v3",
    ) -> None:
        if sys.version_info >= (3, 15):
            raise RuntimeError(
                "Speaker transcription requires the transcribe extra on Python 3.12–3.14"
            )

        import torch
        import torchaudio
        from pyannote.audio import Pipeline

        self.device = torch.device(device)
        self.use_lock = Lock()
        bundle = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
        self.alignment = bundle.get_model().eval().to(self.device)
        labels = bundle.get_labels()
        self.blank = 0
        self.separator = labels.index("|")
        self.labels = {
            label: index for index, label in enumerate(labels) if index > 0 and label != "|"
        }
        model = diarization_model.resolve(strict=True) if diarization_model else COMMUNITY_MODEL
        diarization = Pipeline.from_pretrained(model, token=False if diarization_model else token)
        if diarization is None:
            raise RuntimeError(
                "Unable to load diarization model. Check the model path or Hub access."
            )
        self.diarization = diarization
        self.diarization.to(self.device)

        self.worker: ProcessPoolExecutor | None = None
        self.recognizer: _Recognizer | None = None
        # PyAV's bundled FFmpeg and TorchCodec's system FFmpeg register the same
        # Objective-C capture classes on macOS. Start the ASR stage separately.
        if sys.platform == "darwin":
            self.worker = ProcessPoolExecutor(
                max_workers=1,
                mp_context=get_context("spawn"),
                initializer=_start_recognizer,
                initargs=(device, compute_type, model_name),
            )
            weakref.finalize(self, self.worker.shutdown, wait=False, cancel_futures=True)
        else:
            self.recognizer = _Recognizer(device, compute_type, model_name)

    def _align(self, segment: dict[str, Any], waveform: torch.Tensor) -> list[dict[str, Any]]:
        import torch
        from torchaudio.functional import forced_align, merge_tokens

        words = [{"word": word} for word in segment["text"].split()]
        words_and_tokens = [
            (word, [self.labels[c] for c in word["word"].upper() if c in self.labels])
            for word in words
        ]
        targets: list[int] = []
        for _, tokens in words_and_tokens:
            if tokens:
                if targets:
                    targets.append(self.separator)
                targets.extend(tokens)
        start = max(0, round(segment["start"] * SAMPLE_RATE))
        end = min(waveform.shape[-1], round(segment["end"] * SAMPLE_RATE))
        if not targets or end - start < 400:
            return words

        with torch.inference_mode():
            emissions, _ = self.alignment(waveform[:, start:end].to(self.device))
            required = len(targets) + sum(
                a == b for a, b in zip(targets, targets[1:], strict=False)
            )
            if emissions.shape[1] < required:
                return words
            path, scores = forced_align(
                emissions.cpu().log_softmax(-1),
                torch.tensor([targets], dtype=torch.int32),
                blank=self.blank,
            )
            spans = merge_tokens(path[0], scores[0].exp(), blank=self.blank)
        if [span.token for span in spans] != targets:
            raise RuntimeError("Forced alignment did not return the requested CTC target")

        seconds_per_frame = (end - start) / (SAMPLE_RATE * emissions.shape[1])
        cursor = 0
        for word, tokens in words_and_tokens:
            if not tokens:
                continue
            matched = spans[cursor : cursor + len(tokens)]
            cursor += len(tokens) + 1
            word.update(
                {
                    "start": round(start / SAMPLE_RATE + matched[0].start * seconds_per_frame, 3),
                    "end": round(start / SAMPLE_RATE + matched[-1].end * seconds_per_frame, 3),
                    "score": round(sum(span.score for span in matched) / len(matched), 3),
                }
            )
        return words

    def transcribe(self, audio_file: str | Path, batch_size: int) -> list[dict[str, Any]]:
        with self.use_lock:
            return self._transcribe(Path(audio_file).resolve(strict=True), batch_size)

    def _transcribe(self, path: Path, batch_size: int) -> list[dict[str, Any]]:
        import torch
        from pyannote.audio.pipelines.speaker_diarization import DiarizeOutput

        if self.worker is not None:
            segments = self.worker.submit(_recognize_in_worker, path, batch_size).result()
        else:
            assert self.recognizer is not None
            segments = self.recognizer.transcribe(path, batch_size)
        if not segments:
            return []

        waveform = torch.from_numpy(_read_audio(path)).unsqueeze(0)
        with torch.inference_mode():
            output = self.diarization({"waveform": waveform, "sample_rate": SAMPLE_RATE})
        if not isinstance(output, DiarizeOutput):
            raise RuntimeError("Diarization model did not return speaker annotations")
        turns = sorted(
            (turn.start, turn.end, speaker)
            for turn, _, speaker in output.speaker_diarization.itertracks(yield_label=True)
        )
        result = []
        for segment in segments:
            words = self._align(segment, waveform)
            timed = [word for word in words if "start" in word]
            if timed:
                segment.update(start=timed[0]["start"], end=timed[-1]["end"])
            segment["words"] = words
            _add_speaker(segment, turns)
            for word in timed:
                _add_speaker(word, turns)
            result.extend(_split_speaker_turns(segment))
        return result
