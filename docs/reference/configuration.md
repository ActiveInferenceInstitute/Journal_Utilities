# Configuration Reference

Journal Utilities is configured via a single `config.ini` file in the project root.
This file controls the pipeline's behavior across download, export, and interface
serving. Supply secrets and machine-specific overrides as
[environment variables](#environment-variables); see `.env.example`.

## File Format

Standard INI format. Boolean values can be `true`/`false`. Empty values use internal
defaults.

## Sections

### `[general]`

Global settings (read by `run.py`).

| Key | Default | Description |
| :--- | :--- | :--- |
| `data_dir` | `data/output` | Base directory for all downloaded and generated files. |
| `log_level` | `INFO` | Verbosity of console output (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |

### `[download]`

Controls the download step (`uv run python run.py download`). The standalone
`scripts/download_channel.py` mirrors these as CLI flags.

| Key | Default | Description |
| :--- | :--- | :--- |
| `transcripts` | `true` | Download subtitles (.vtt/.txt). |
| `audio` | `true` | Download audio tracks. |
| `video` | `false` | Download full video files. |
| `resume` | `true` | Skip files that already exist. |
| `max_videos` | `0` | Stop after N videos (0 = unlimited). |
| `delay` | `1` | Seconds to wait between requests (rate limiting). |
| `cookies_from_browser` | | Browser to extract cookies from (`chrome`, `firefox`) to bypass 403s. ⚠ See the cookie-safety note in `AGENTS.md` — never commit `cookies.txt`. |
| `audio_format` | `mp3` | Format for audio downloads (`mp3`, `wav`, `m4a`). |
| `video_quality` | `best` | Video quality selector (`best`, `720p`, `480p`, `360p`). |
| `transcript_languages` | `en` | Comma-separated list of languages to download (e.g. `en,es`). |

### `[transcribe]`

**Reserved.** The scripts read CLI flags. Use `scripts/transcribe_missing.py --max-files N`
for Apple Silicon MLX or `scripts/transcribe_worklist.py --batch-size N` for
[speaker transcription](../pipeline/transcription.md). The worklist defaults to CUDA.
Use `--device cpu --compute-type int8` for CPU inference.

| Key | Default | Description |
| :--- | :--- | :--- |
| `engine` | `mlx-whisper` | The selected script determines the engine. The legacy `whisperx` setting has no effect. |
| `model` | `mlx-community/whisper-large-v3-turbo` | Model ID (HuggingFace repo or local path). |
| `max_files` | `0` | Unused. The local CLI selects all missing files by default and none with `--max-files 0`. |

### `[export]`

Controls `src/journal_utilities/export/exporter.py` (`run.py export`).

| Key | Default | Description |
| :--- | :--- | :--- |
| `plaintext` | `true` | Generate `.txt` files. |
| `pdf` | `true` | Generate `.pdf` files. |
| `markdown` | `true` | Generate `.md` files with YAML frontmatter. |
| `json` | `true` | Generate `.json` files with metadata. |
| `html` | `true` | Generate standalone `.html` files. |
| `output_dir` | `data/export` | Directory where exported files will be saved. |

### `[interface]`

Controls the Web UI (`uv run python run.py serve`).

| Key | Default | Description |
| :--- | :--- | :--- |
| `host` | `127.0.0.1` | Bind address. An empty value binds to loopback. Set a non-loopback address explicitly to allow remote access. |
| `port` | `8000` | Port to listen on. An empty value uses the default. |

`run.py serve` checks the selected bind address and port and leaves any existing
listener untouched.

### `[database]`

**Informational only — no code reads this section.** The SurrealDB connection is
environment-driven: `journal_utilities.data` reads `DB_URL` / `DB_USER` /
`DB_PASSWORD` / `DB_NAME` / `DB_NAMESPACE`, and `journal_utilities.rag` reads the
`SURREALDB_*` equivalents (see `.env.example`). The values below mirror the common
defaults.

`make db-start` binds SurrealDB to loopback (`DB_BIND=127.0.0.1:8080`) and stores
its data in the gitignored `data/database/`. A non-loopback `DB_BIND` is refused
while `DB_PASS` is still the default `root`, so local-only access is the safe
default.

| Key | Default | Description |
| :--- | :--- | :--- |
| `url` | `ws://localhost:8080/rpc` | Database WebSocket URL. |
| `user` | `root` | Username. |
| `password` | `root` | Password. |
| `namespace` | `actinf` | Namespace. |
| `database` | `actinf` | Database name. |

### `[pipeline]`

Controls the default pipeline steps (`uv run python run.py` with no subcommand).

| Key | Default | Description |
| :--- | :--- | :--- |
| `config` | `true` | Show config summary step. |
| `validate` | `true` | Validate data directories and content. |
| `export` | `true` | Export transcripts to configured formats. |
| `test` | `true` | Run the test suite. |
| `serve` | `true` | Start the web interface (final step). |
| `test_strict` | `true` | If `true`, abort the pipeline on test failures; set `false` only for diagnostics. |

## Environment Variables

`run.py` does not load `.env` automatically. Export the variables required for
your command or explicitly load them with your environment manager before
launching the CLI. If you keep a local `.env`, copy `.env.example` and never
commit the real file.

| Variable | Used By | Purpose |
| :--- | :--- | :--- |
| `HF_TOKEN` / `HUGGINGFACE_TOKEN` | Speaker transcription | The worklist checks these in order for Community-1 Hub access. A local `--diarization-model` needs neither. The database entry point reads only `HF_TOKEN`. |
| `CODA_API_TOKEN` | `make fetch-coda` | Coda session data. |
| `COHERE_API_KEY` | `journal_utilities.rag` | Entity extraction. |
| `COHERE_MODEL` | `journal_utilities.rag` | Cohere model (default `command-a-03-2025`). |
| `OLLAMA_BASE_URL` | chat (`chat_engine.py`) | Ollama API URL (default `http://localhost:11434`). |
| `OLLAMA_MODEL` | chat (`chat_engine.py`) | Chat model (default `gemma3:4b`). |
| `CHAT_MAX_CONTEXT` / `CHAT_MAX_HISTORY` / `CHAT_MAX_SESSIONS` | chat (`chat_engine.py`) | Context size, history length, session cap — see `docs/operations/chat_engine.md`. |
| `DB_URL` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` / `DB_NAMESPACE` | `journal_utilities.data` | SurrealDB connection — see `docs/reference/data.md`. |
| `SURREALDB_URL` / `SURREALDB_USERNAME` / `SURREALDB_PASSWORD` / `SURREALDB_DATABASE` / `SURREALDB_NAMESPACE` | `journal_utilities.rag` | SurrealDB graph connection — see `docs/operations/rag.md`. |
| `PRIVATE_VIDEOS_PATH` | `journal_utilities.youtube` | Where the private-video registry is stored (default: `<repo>/data/private_videos.json`, gitignored). Readers accept both `private_video_ids` and legacy `videos[].video_id`. |
| `PORT` / `HOST` | Web UI (`interface/app.py`, `run.py serve`) | Port and bind address overrides. With `run.py serve`, an unset `HOST` or empty or unset `PORT` uses the INI setting. An explicitly empty `HOST` binds to loopback. Defaults are `8000` and `127.0.0.1`. |
| `JOURNAL_UI_ALLOWED_ORIGINS` / `CORS_ALLOW_ORIGINS` | Web UI (`interface/app.py`) | Comma-separated browser-origin allowlist; `*` is rejected. If set, `JOURNAL_UI_ALLOWED_ORIGINS` takes precedence, with an empty value granting no cross-origin access. Otherwise a nonempty `CORS_ALLOW_ORIGINS` overrides the local default below. |

The default CORS origins are HTTP `localhost`, `127.0.0.1`, and any additional
loopback IP selected as the bind host, on the selected port. With `run.py serve`
this includes a port set only in `[interface]`. A non-loopback bind address does
not add a trusted origin. Port `0` selects an ephemeral port and supplies no
default cross-origin access.
