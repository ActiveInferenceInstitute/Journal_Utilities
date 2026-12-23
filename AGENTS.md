# AGENTS.md

> [!IMPORTANT]
> **READ THIS FILE FIRST** before attempting any changes. This repository follows strict architectural and documentation standards.

## 1. Project Overview

Journal-Utilities is a modular, config-driven system for processing the Active Inference Institute's digital library.

### Core Pipelines

| Pipeline | Source | Key Files | Doc Reference |
| :--- | :--- | :--- | :--- |
| **YouTube** | `src/journal_utilities/youtube/` | `channel.py`, `categorizer.py` | [docs/pipeline/youtube.md](docs/pipeline/youtube.md) |
| **Download** | `src/journal_utilities/download/` | `downloader.py` | [docs/pipeline/youtube_download.md](docs/pipeline/youtube_download.md) |
| **Transcription** | `src/journal_utilities/transcribe/` | `transcriber.py` (MLX), `transcribe.py` (CPU/CUDA) | [docs/pipeline/transcription.md](docs/pipeline/transcription.md) |
| **Data** | `src/journal_utilities/data/` | `database.py`, `importer.py` | [docs/reference/data.md](docs/reference/data.md) |
| **RAG** | `src/journal_utilities/rag/` | `main.py`, `extractors/` | [docs/operations/rag.md](docs/operations/rag.md) |
| **Export** | `src/journal_utilities/export/` | `exporter.py` | [docs/pipeline/export.md](docs/pipeline/export.md) |
| **Render** | `src/journal_utilities/render/` | `renderer.py` | [docs/pipeline/render.md](docs/pipeline/render.md) |
| **Interface** | `src/journal_utilities/interface/` | `app.py`, `chat_engine.py` | [docs/operations/web_interface.md](docs/operations/web_interface.md) |
| **Site** | `src/journal_utilities/site/` | `builder.py`, `pages_site.py`, `sitemap.py` | [docs/operations/site.md](docs/operations/site.md) |
| **Ingest** | `src/journal_utilities/ingest/` | `enumerate.py`, `ytdlp.py`, `scaffold.py` | [docs/pipeline/m3-ingest.md](docs/pipeline/m3-ingest.md) |

The generated journal boundary is maintained by the scripts in `scripts/`. Use
`enrich_metadata.py` for explicit metadata enrichment, then
`repair_split_transcripts.py`, `generate_journal_indexes.py`, and finally the
read-only `validate_journal.py` gate. The sibling checkout and channel manifest
must be passed explicitly when operating outside the default layout.

### Release-hosted generated corpora

Generated data is never committed when it is large and reproducible. The
2026-12-09 decision (issue 006, option B) keeps `data/output/*.simple.json`,
`*.simple.txt`, legacy `.vtt`, and the small state files tracked, and moves the
full-detail transcript JSONs to GitHub releases `corpus-full-json-<date>`. The
2026-12 snapshot is the first release; the manifests carry exact counts and digests.

- Never `git add` a full-detail JSON (`<id>.json`, `youtube_<id>.json`,
  `transcripts/<id>.json`) or a Journal raw layer (`transcript.json` over 1 MiB,
  `captions/**/*.srt`, `assets/csv/**/*.csv`). History is never rewritten.
- A release has two tracked TSVs: `release-manifest-<date>.tsv` (bundle digest
  and destination) and `release-inventory-<date>.tsv` (per-member digests).
- After a transcription batch: `python scripts/stage_corpus_release.py --date
  <date>`, commit the manifests, add a row to `agents/release-requests.tsv`, and
  let the supervisor upload/verify. Never upload from a dirty tree.
- Restore with `scripts/fetch_release_assets.sh corpus`; it verifies the bundle
  and every member digest. Readers that need a missing release-listed file must
  name that command instead of raising a bare `FileNotFoundError`.
- Journal raw layers use the same contract with a layer manifest
  (`scripts/journal_raw_layers.py plan|validate`). The full contract, consumer
  commands for ActiveInferenceJournal/008-010, and the publishing runbook are in
  [`docs/pipeline/release-assets.md`](docs/pipeline/release-assets.md).

## 2. Agent Guidelines

### General Rules

1. **Configuration First**: Never hardcode paths or settings. Use `config.ini` (via `run.py` config loader).
2. **Modular Docs**: If you modify a module (e.g., `rag`), you **MUST** update its corresponding doc file (`docs/operations/rag.md`).
3. **Linting**: Ensure all markdown and python code is lint-free.
4. **Testing**: Run `uv run python run.py gate` before submitting changes.

### Common Tasks

#### Adding a New Dependency

1. Add to `pyproject.toml` under the correct dependency group (e.g., `[project.optional-dependencies]`).
2. Run `uv sync`.
3. Update `AGENTS.md` or the specific module doc if the dependency is significant.

#### Modifying the Database Schema

1. Check `src/journal_utilities/data/database.py`.
2. If adding a new table, document it in `docs/reference/data.md`.
3. Ensure `importer.py` audit trails cover the new data.

#### Improving Prompt Engineering

1. Edit `src/journal_utilities/interface/chat_engine.py`.
2. Test changes with the `gemma3:4b` model (the default).
3. Document prompt changes in `docs/operations/chat_engine.md`.

## 3. Development Workflow

### Environment

Start at the repository root. Follow the [source guide](src/AGENTS.md) and the closest module guidance before editing a pipeline. Use the environment from the [gate runbook](docs/RUN_GUIDE.md) for the default checks. Install the transcription backend for the target platform only when needed.

```bash
uv sync --frozen --extra rag --extra interface --extra export --extra youtube --dev
uv run --frozen python run.py --help
uv run --frozen python run.py gate docs
```

### Running the App

Use `run.py` as the application entry point. The documentation check covers relative links and publication identity fixtures. Run the full gate before submission. Preserve existing measurements unless deliberately refreshing the reports.

Inspect the active output locations and network requirements first. A bare invocation follows the configured pipeline, including export and serve when enabled. Use explicit subcommands for a single operation.

```bash
uv run python run.py full       # Run full pipeline
uv run python run.py serve      # Start web UI
uv run python run.py journal-check  # Validate sibling journal (read-only)
```

## 4. Documentation Standards

- **Format**: GitHub Flavored Markdown.
- **Diagrams**: Use Mermaid (`mermaid`) for flows and architectures.
- **Linking**: Use relative links for file references.
- **Signposting**: `README.md` is the index; `docs/*.md` are the details.

## Architecture

```text
src/journal_utilities/
├── youtube/                # YouTube API and data handling
│   ├── channel.py          # Channel enumeration (yt-dlp --flat-playlist)
│   ├── playlist.py         # Playlist enumeration and metadata
│   ├── youtube.py          # URL builder helpers
│   └── categorizer.py      # Video categorization by series/type
├── download/               # Download management
│   └── downloader.py       # Download transcripts/audio/video per-video
├── transcribe/             # Transcription engines
│   ├── transcriber.py      # Local Whisper (mlx-whisper)
│   ├── transcribe.py       # Speaker transcription service and writers
│   └── speaker_backend.py  # Faster Whisper, wav2vec2 and Community-1
├── data/                   # Data storage and database
│   ├── database.py         # Database models and queries
│   └── importer.py         # Session import with audit trail
├── interface/              # Web interface (FastAPI SPA)
│   ├── app.py              # FastAPI server + REST API
│   ├── data_loader.py      # Video manifest from data/output/
│   ├── chat_engine.py      # Ollama RAG chat engine
│   └── static/             # HTML, CSS, JS frontend
├── rag/                    # Entity extraction pipeline
│   ├── main.py             # Pipeline orchestrator
│   ├── extractors/         # Cohere AI extraction
│   ├── graph/              # SurrealDB graph client
│   ├── models/             # Pydantic entity models
│   ├── schemas/            # JSON schemas for extraction
│   └── adapters/           # Entity format conversion
├── render/                 # Content rendering
│   └── renderer.py         # Markdown/HTML rendering
├── export/                 # Transcript export
│   └── exporter.py         # Plaintext, PDF, Markdown, JSON, HTML
├── ingest/                 # Channel enumeration/scaffold ingest helpers
│   ├── enumerate.py        # Channel enumeration helpers
│   ├── ytdlp.py            # yt-dlp invocation helpers
│   ├── scaffold.py         # Course scaffold helpers
│   └── diff.py             # Manifest reconciliation
├── site/                   # Static GitHub Pages generation
│   ├── builder.py          # SPA bundle builder
│   ├── pages_site.py       # Per-item static pages
│   └── sitemap.py          # sitemap.xml/robots.txt
├── llm/                    # LLM tool integration (placeholder)
└── utils/                  # General utilities
```

## Key Entry Points

| Task | Command | Main File |
| :--- | :--- | :--- |
| Show config | `uv run python run.py config` | `run.py` + `config.ini` |
| Export transcripts | `uv run python run.py export` | `export/exporter.py` |
| Download content | `uv run python run.py download` | `downloader.py` |
| Start web interface | `uv run python run.py serve` | `interface/app.py` |
| Run full pipeline | `uv run python run.py full` | `run.py` |
| Run tests | `uv run python run.py test` | pytest |
| Run the gate | `uv run python run.py gate` | `run.py` + `docs/RUN_GUIDE.md` |
| Check sibling journal | `uv run python run.py journal-check` | `scripts/validate_journal.py` |
| Enumerate channel | `python scripts/download_channel.py --enumerate-only` | `channel.py` |
| Local Whisper | `uv run --frozen --extra transcribe-local python scripts/transcribe_missing.py` | `transcriber.py` |
| Entity extraction | `make extract-entities` | `rag/main.py` |
| Build static site | `uv run python scripts/build_pages_site.py --apply` | `site/builder.py` |

## Configuration

All pipeline options live in `config.ini` (plaintext INI format):

- `[general]` — data directory, log level
- `[download]` — transcript/audio/video flags, cookies, rate limiting
- `[transcribe]` — reserved, the transcription scripts read CLI flags
- `[export]` — enabled formats, output directory
- `[interface]` — host, port
- `[database]` — informational mirror of the `DB_*` env vars; no code reads this
  section (see `docs/reference/configuration.md`)

## Testing

- Tests prefer real methods and real fixtures; mocks are reserved for external
  I/O that can't run in CI (live SurrealDB, Cohere API, Ollama, GPU inference,
  network downloads). See `tests/AGENTS.md`.
- Run: `uv run python run.py gate` (lint, format, types, tests, docs, gnn) or one
  arm, e.g. `uv run python run.py gate test`. CI calls the same commands; see
  `docs/RUN_GUIDE.md`.
- Coverage: `uv run python run.py gate test-cov` measures the CI selection against
  the declared floor; `gate test-full` adds the network tests. Coverage is opt-in, not
  in pytest's default `addopts`, but CI now runs `test-cov` on every push and PR.

## Environment Variables

Copy `.env.example` to `.env` and set the variables needed for each operation.

- `HF_TOKEN` or `HUGGINGFACE_TOKEN` — Community-1 Hub access for the speaker worklist
- `CODA_API_TOKEN` — Coda session data
- `COHERE_API_KEY` — Entity extraction
- `OLLAMA_MODEL` — Chat model (default: `gemma3:4b`)
- `OLLAMA_BASE_URL` — Ollama API URL (default: `http://localhost:11434`)

## Code Patterns

- **Dataclasses & Enums**: Structured results (`DownloadResult`, `TranscriptionResult`, `ExportResult`)
- **Async-first**: Database operations use `asyncio`
- **Pydantic models**: Type-safe entity definitions
- **Structured logging**: `logging.getLogger(__name__)` throughout
- **Skip-existing**: All download/transcription/export functions support `skip_existing=True`
- **Config-driven**: `run.py` reads `config.ini` via `configparser`
- **User-Agent**: All `yt-dlp` calls MUST use a modern browser User-Agent to avoid 403s
- **Cookies**: The downloader runs cookie-free by default. Never write cookies into a
  tracked path and never commit `cookies.txt`; never pass `--cookies-from-browser`
  into a tracked path

## Optional Dependencies

| Group | Install | Purpose |
| :--- | :--- | :--- |
| `transcribe-local` | `uv sync --frozen --extra transcribe-local` | `mlx-whisper` for Apple Silicon |
| `transcribe` | `uv sync --frozen --python 3.14 --extra transcribe` | Speaker transcription on CPU or CUDA |
| `interface` | `uv sync --frozen --extra interface` | FastAPI, uvicorn, httpx |
| `export` | `uv sync --frozen --extra export` | fpdf2 for PDF export |
| Gate environment | `make install-dev` | Testing, linting and type checking without transcription engines |

## Downloader credential handling

The standard downloader run is cookie-free. Never write `cookies.txt` to a tracked path or commit it. Keep any authorized session material outside the repository. When investigating downloader behavior, reproduce with public fixture inputs before using a live source. [scripts/README.md](scripts/README.md) records the available entry points.
