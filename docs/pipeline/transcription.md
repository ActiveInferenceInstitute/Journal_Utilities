# Transcription Module

The Transcription module (`src/journal_utilities/transcribe/`) provides two distinct engines for converting audio to text, optimized for different hardware architectures.

## Architecture

| Engine | File | Hardware | Features |
| :--- | :--- | :--- | :--- |
| **MLX-Whisper** | `transcriber.py` | Apple Silicon (M1/M2/M3) | Local plain text without word timestamps |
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

The speaker transcription profile uses released Faster Whisper, CTranslate2,
Torch, TorchAudio, TorchCodec and pyannote.audio packages. Its locked Python
range is 3.12–3.14. ONNX Runtime currently bounds the supported Faster Whisper
ABI. The core and Apple Silicon MLX profile keep their independent Python
support.

## 1. Local Transcription (MLX-Whisper)

Designed for local development on macOS. It serves as a fallback when YouTube captions are unavailable.

### Usage (Local)

```bash
# Preview with site packages disabled. No model or download is needed.
python3 -I -S scripts/transcribe_missing.py --dry-run --max-files 5

# Only after reviewing the locked transcribe-local profile and model source
uv run --frozen --extra transcribe-local python scripts/transcribe_missing.py --max-files 5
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

Designed for production-grade transcription with speaker identification (diarization)
and word-level alignment. Journal transcripts produced here follow the raw-vs-derived
design — `transcript.json` keeps machine `SPEAKER_NN` labels forever; human names live
only in `metadata.json` `parts[].speakers` (see [`JOURNAL_SCHEMA.md`](../reference/JOURNAL_SCHEMA.md)).

### Requirements

- Python 3.12–3.14 and FFmpeg
- Apple Silicon with macOS 14 or newer for CPU inference, or Linux x86-64 with
  an NVIDIA driver supporting CUDA 12.6 for the locked CUDA profile
- Access to [Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1)
  through a Hugging Face token or a local copy of that model directory

The Linux x86-64 profile selects the CUDA 12.6 builds of Torch, TorchAudio
and TorchCodec from the official PyTorch index. The Linux ARM64 lock selects
their CPU builds.

The journal workflow is resumable and defaults to a dry-run plan.

```sh
uv run --frozen python scripts/transcribe_worklist.py
uv run --frozen --python 3.14 --extra transcribe python scripts/transcribe_worklist.py --run
```

For CPU, append `--device cpu --compute-type int8`. For local diarization
weights, append `--diarization-model /path/to/community-1`. The local model
directory must contain its configuration and original checkpoint files.

(`make transcribe` runs the **local** `mlx-whisper` pipeline instead —
`scripts/transcribe_missing.py` — see "Local Transcription" above.)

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
retain their text. On macOS, the service uses one persistent recognition worker so
PyAV and TorchCodec load their FFmpeg libraries into separate processes.

- `.json` contains the full segment and word data.
- `.simple.json` contains the simplified segment list.
- `.simple.txt` contains the speaker-labeled transcript.

### Configuration

Environment variables controls behavior:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `HF_TOKEN` | HuggingFace Access Token | Required |
| `BATCH_SIZE` | GPU inference batch size | `48` |
| `COMPUTE_TYPE` | Precision (`float16`, `int8`) | `float16` |
