# Transcription Module

The Transcription module (`src/journal_utilities/transcribe/`) provides two distinct engines for converting audio to text, optimized for different hardware architectures.

## Architecture

| Engine | File | Hardware | Features |
| :--- | :--- | :--- | :--- |
| **MLX-Whisper** | `transcriber.py` | Apple Silicon (M1/M2/M3) | Local plain text without word timestamps |
| **WhisperX** | `transcribe.py` | NVIDIA GPU (CUDA) | Speaker diarization, word-level alignment, batching |

### Choose the dependency profile

| Operation | Required extras | First optional import |
| :--- | :--- | :--- |
| Inspect a worklist or import the service definition | None for the transcription engines | Neither engine loads during module import |
| Run a file worklist with WhisperX | `transcribe` | Constructing `TranscriptionService` loads WhisperX |
| Query pending sessions in SurrealDB and transcribe | `rag` and `transcribe` | `process_untranscribed_sessions` checks the database client before loading models |
| Run the local Apple Silicon engine | `transcribe-local` | MLX uses a separate package and runtime |

The file worklist does not open a database. The database workflow uses the
[SurrealDB async client](../reference/data.md). Installing the GPU extra alone
does not supply that client. The isolated import tests run with site packages
disabled and exercise each dependency boundary without credentials or audio.

The [optional transcription upgrade](https://github.com/ActiveInferenceInstitute/Journal_Utilities/issues/74)
is still open. Both transcription extras currently resolve Torch through their
own dependency graphs. Review each graph and the target platform before use.
For a parent update, compare the diarization constructor and its default
speaker model with the locked source. The current service passes `use_auth_token`
and `device`. A constructor expecting `token` instead requires an adapter change
and a new end-to-end smoke test. Passing import checks alone establishes no
model, accelerator or package compatibility.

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

## 2. GPU Transcription (WhisperX)

Designed for production-grade transcription with speaker identification (diarization)
and word-level alignment. Journal transcripts produced here follow the raw-vs-derived
design — `transcript.json` keeps machine `SPEAKER_NN` labels forever; human names live
only in `metadata.json` `parts[].speakers` (see [`JOURNAL_SCHEMA.md`](../reference/JOURNAL_SCHEMA.md)).

### Requirements

- NVIDIA GPU with CUDA 12+
- HuggingFace Token (for `pyannote/speaker-diarization-3.1`)

### Usage (GPU)

The journal workflow is driven by `scripts/transcribe_worklist.py` (GPU, resumable,
dry-run plan by default; add `--run` to transcribe):

```bash
# Plan which items still need WhisperX + diarization (dry run)
uv run python scripts/transcribe_worklist.py

# Run WhisperX transcription + diarization for items missing transcripts
uv run python scripts/transcribe_worklist.py --run
```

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
reads model credentials or initializes WhisperX. Both retain the ordinary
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

The `TranscriptionService` class orchestrates a complex pipeline:

1. **Transcription**: `whisperx.load_model("large-v3")` converts audio to text.
2. **Alignment**: Aligns inaccurate Whisper timestamps using a wav2vec2 model.
3. **Diarization**: Uses `pyannote.audio` to identify "Speaker A", "Speaker B", etc.
4. **Assignment**: Assigns speakers to word segments.
5. **Output**:
    - `.json`: Full Word-level data with timestamps and speakers.
    - `.simple.json`: Simplified segment list.
    - `.txt`: Human-readable transcript with speaker labels.

### Configuration

Environment variables controls behavior:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `HF_TOKEN` | HuggingFace Access Token | Required |
| `BATCH_SIZE` | GPU inference batch size | `48` |
| `COMPUTE_TYPE` | Precision (`float16`, `int8`) | `float16` |
