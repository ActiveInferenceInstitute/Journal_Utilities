# Transcription Module

Use MLX to fill missing plain text on Apple Silicon. Use the speaker pipeline
when the journal needs word timings and diarization. Both live in
[`src/journal_utilities/transcribe/`](../../src/journal_utilities/transcribe/README.md).

## Architecture

| Engine | File | Hardware | Features |
| :--- | :--- | :--- | :--- |
| **MLX-Whisper** | `transcriber.py` | Apple Silicon | Local plain text without word timestamps |
| **Speaker transcription** | `transcribe.py` | Apple Silicon CPU or Linux x86-64 CUDA | Speaker diarization, word-level alignment, batching |

### Choose the dependency profile

| Operation | Required extras | First optional import |
| :--- | :--- | :--- |
| Inspect a worklist or import the service definition | None for the transcription engines | Neither engine loads during module import |
| Run a speaker-labeled file worklist | `transcribe` | Constructing `TranscriptionService` loads the inference backend |
| Query pending sessions in SurrealDB and transcribe | `rag` and `transcribe` | `process_untranscribed_sessions` checks the database client before loading models |
| Run the local Apple Silicon engine | `transcribe-local` | MLX uses a separate package and runtime |

The file worklist does not open a database. The database workflow uses the
[SurrealDB async client](../reference/data.md). Installing the GPU extra alone
does not supply that client. The isolated import tests run with site packages
disabled and exercise each dependency boundary without credentials or audio.

Install with `uv` from the repository root to use the indexes in
[`pyproject.toml`](../../pyproject.toml) and hashes in [`uv.lock`](../../uv.lock).
The base install and [development environment](../RUN_GUIDE.md#environment)
omit both engines. Each inference command below selects its own extra.

| Extra | CPython | Target | Locked Torch / TorchAudio / TorchCodec |
| --- | --- | --- | --- |
| `transcribe` | 3.12–3.14 | macOS 14+ on Apple Silicon, CPU | PyPI 2.13.0 / 2.11.1 / 1.0.0 |
| `transcribe` | 3.12–3.14 | Linux x86-64, CUDA 12.6 | [cu126](https://download.pytorch.org/whl/cu126) 2.13.0 / 2.11.0 / 0.17.0 |
| `transcribe` | 3.12–3.14 | Linux ARM64, CPU wheels | [cpu](https://download.pytorch.org/whl/cpu) 2.13.0 / 2.11.1 / 1.0.0 |
| `transcribe-local` | 3.12–3.14 / 3.15 | macOS 14+ on Apple Silicon | PyPI Torch 2.13.0 / 2.15.0 respectively, without TorchAudio or TorchCodec |

The speaker pipeline uses Faster Whisper, CTranslate2 and pyannote.audio.
Neither engine requires WhisperX or TorchVision. ONNX Runtime limits the
speaker backend to Python 3.12–3.14. On 3.15, `transcribe` selects only base
dependencies. Outside Apple Silicon macOS, `transcribe-local` also selects
only base dependencies. The installer selects wheels by OS and architecture.
The `--device` option controls inference.

The [profile tests](../../tests/journal_utilities/test_transcription_profiles.py)
evaluate the frozen dependency markers offline. [PR #109](https://github.com/ActiveInferenceInstitute/Journal_Utilities/pull/109)
reports speaker inference on Apple Silicon CPU and a Linux NVIDIA T4 with
synthetic audio. The Linux ARM64 row describes wheel selection only.

For a runtime check use a short, approved public or synthetic recording in
a fresh output directory. Verify nonempty text and skip-existing behavior for MLX.
For speaker transcription verify the device, finite ordered word intervals,
the expected speaker changes and agreement across all three outputs.

### Model provenance

The lock covers Python packages. Record the model publisher, exact revision,
configuration and checkpoint SHA-256 digests separately. Verify them against
the trusted source before loading. Retain the audio digest, lock digest,
Python version, device and compute type with each result. Keep tokens, model
files and test audio outside the repository.

The MLX command accepts a verified model directory via `--model`. The speaker
pipeline can fetch Faster Whisper `large-v3`, TorchAudio's
`WAV2VEC2_ASR_BASE_960H` and pyannote Community-1 independently.
`--diarization-model` supplies only the Community-1 directory. A fresh run
can still download recognition and alignment weights and missing audio.
Use [offline cache replay](#offline-cache-replay) to assemble existing results
without loading any model.

## 1. Local Transcription (MLX-Whisper)

Designed for local development on macOS. It serves as a fallback when YouTube captions are unavailable.

### Usage (Local)

```bash
# Preview with site packages disabled. No model or download is needed.
python3 -I -S scripts/transcribe_missing.py --dry-run --max-files 5

# Supply a verified local model or omit --model to use the default Hub model.
uv run --frozen --extra transcribe-local python scripts/transcribe_missing.py \
    --model /path/to/verified-mlx-model --max-files 5
```

The preview and the batch select the first five eligible paths in filename
order, skipping files with nonempty text transcripts before applying the cap.
Each run checks the directory again, so changing the inputs can change the
selection. Zero selects no files and skips model loading. Negative limits fail
before transcription. Omitting the limit selects every eligible file.

### Implementation Details (`transcriber.py`)

- **Model**: Defaults to `mlx-community/whisper-large-v3-turbo`.
- **Logic**:
    1. Enumerates audio files in `data/output/audio/`.
    2. Checks if a corresponding `.txt` exists in `data/output/transcripts/`.
    3. Transcribes missing files using `mlx_whisper.transcribe()`.
    4. Saves result as plaintext.

## 2. Speaker Transcription

The speaker pipeline assigns anonymous labels and aligns English words.
`transcript.json` preserves machine `SPEAKER_NN` labels. Human names live
only in `metadata.json` `parts[].speakers` (see [`JOURNAL_SCHEMA.md`](../reference/JOURNAL_SCHEMA.md)).

### Requirements

- Python 3.12–3.14 and FFmpeg
- Apple Silicon with macOS 14 or newer for CPU inference, or Linux x86-64 with
  an NVIDIA driver supporting CUDA 12.6 for the locked CUDA profile
- Access to [Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1)
  through a Hugging Face token or a local copy of that model directory

The journal workflow is resumable and defaults to a dry-run plan. Use the
same journal and cache paths for both commands. The run command writes
complete items to that checkout. Uncached WAV downloads use the shared
browser User-Agent and a 600-second timeout. Only completed downloads enter
the cache. A timeout or alignment failure skips the affected item, allows
later items to run and makes the command exit nonzero.

```sh
uv run --frozen python scripts/transcribe_worklist.py \
    --journal /path/to/review --work-dir /path/to/fresh-cache
uv run --frozen --python 3.14 --extra transcribe python scripts/transcribe_worklist.py \
    --journal /path/to/review --work-dir /path/to/fresh-cache --run --max-videos 1
```

For CPU, append `--device cpu --compute-type int8`. For local diarization
weights, append `--diarization-model /path/to/community-1`. The local model
directory must contain its configuration and original checkpoint files.

`make transcribe` runs the [local MLX pipeline](#1-local-transcription-mlx-whisper)
on Apple Silicon.

### Offline cache replay

For a model migration, preserve the original results in their own directory.
Use a separate cache per model, checkpoint revision, backend and device.
Record the model source, revision, artifact digests and runtime versions
alongside each run. A matching filename alone cannot establish which
weights or audio produced it.

```sh
uv run --frozen python scripts/transcribe_worklist.py --journal ../review --work-dir ../cache --cached-only
uv run --frozen python scripts/transcribe_worklist.py --journal ../review --work-dir ../cache --cached-only --run
```

The first command inspects the missing-item worklist. The second assembles
complete items in the review checkout. Neither command downloads audio,
reads model credentials or initializes inference. Both retain the ordinary
exclusions for private, duplicate and future items. The command returns
a nonzero exit if a required cache is absent or inconsistent. A partial
multipart item is withheld while other complete items can still be written.

Each public video needs a nonempty `.simple.txt` and a `.simple.json`
segment list. The words in the text must agree with the segments in order,
with optional generated speaker headers and normalized whitespace. If
present, time pairs must be finite, nonnegative and ordered within each
segment. Older untimed caches remain readable. A speaker label must be a
string when present. Inspect bad pairs in place before deciding whether to
recompute them in a fresh work directory.

The writer stages both files in the journal directory and uses hard links
to install them without replacing edits. The filesystem must support hard
links. The completion marker `transcript.txt` is installed last. An interrupted
write can resume when the existing JSON matches byte for byte. These checks
establish pair consistency. Alignment quality, speaker identity, raw word
timings and actual device execution need their own evidence.

### Architecture (`transcribe.py`)

`TranscriptionService` preserves the existing raw and simplified output files.
FFmpeg decodes a mono 16 kHz waveform. Faster Whisper batches English speech
recognition with the standard `large-v3` model. TorchAudio's English wav2vec2
checkpoint and CTC alignment assign word intervals and scores. Community-1
assigns speakers by overlap with those intervals. Speaker changes in the
aligned words remain visible in the simplified files. Unalignable words
retain their text. A speaker turn with no aligned words keeps its label
and the parent segment's available bounds. Its words remain untimed.
On macOS, the service uses one persistent recognition worker so
PyAV and TorchCodec load their FFmpeg libraries into separate processes.

- `.json` contains the full segment and word data.
- `.simple.json` contains the simplified segment list.
- `.simple.txt` contains the speaker-labeled transcript.

### Configuration

The worklist accepts the following options. The `[transcribe]` section in
[`config.ini`](../../config.ini) is reserved.

| Option | Purpose | Default |
| :--- | :--- | :--- |
| `--diarization-model` | Verified local Community-1 directory | Hub access with `HF_TOKEN`, falling back to `HUGGINGFACE_TOKEN` |
| `--device` | Inference device | `cuda` |
| `--batch-size` | Recognition batch size | `48` |
| `--compute-type` | Recognition precision | `float16`, use `int8` on CPU |
