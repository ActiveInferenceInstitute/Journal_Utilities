<div align="center">

<img src="docs/ActInferServe.png" alt="Active Inference Institute" width="120">

# Journal-Utilities

**A modular, config-driven pipeline for processing the [Active Inference Institute](https://www.youtube.com/@ActiveInference) video library.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org)
[![CI](https://github.com/ActiveInferenceInstitute/Journal_Utilities/actions/workflows/test.yml/badge.svg)](https://github.com/ActiveInferenceInstitute/Journal_Utilities/actions/workflows/test.yml)
[![License](https://img.shields.io/badge/license-see%20repo-lightgrey)](LICENSE)

*Download · Transcribe · Extract · Export · Browse · Chat*

</div>

---

## Contents

- [How It Works](#how-it-works)
- [Status](#status)
- [Features](#-features)
- [Quick Start](#-quick-start)
- [Architecture](#architecture)
- [Documentation](#-documentation)
- [Testing](#-testing)
- [Journal v2 maintenance](#journal-v2-maintenance)
- [Transcription & speaker naming](#transcription--speaker-naming)
- [Environment](#-environment)
- [Contributing](#-contributing)
- [InstituteOS sidecar](#instituteos-sidecar)

---

## How It Works

```mermaid
graph LR
    subgraph Ingest
        A[🎬 YouTube Channel] -->|yt-dlp| B[📥 Download]
        B --> C[📝 Transcripts]
        B --> D[🎵 Audio]
    end

    subgraph Process
        D -->|mlx-whisper / speaker transcription| C
        C -->|Cohere AI| E[🧠 Entities & Graph]
        C -->|5 formats| F[📄 Export]
    end

    subgraph Serve
        C --> G[🌐 Web Interface]
        E --> G
        G -->|Ollama RAG| H[Chat]
    end

    style A fill:#e63946,color:#fff
    style G fill:#457b9d,color:#fff
    style H fill:#2a9d8f,color:#fff
```

> **One command** runs the configured application pipeline: `uv run python run.py`
> **One file** controls all options: `config.ini` — [see reference →](docs/reference/configuration.md)

---

## Status

Maintained and working. What runs without network or credentials:

- configuration loading, transcript export, the pytest suite (offline tests), the
  static site builder (`scripts/build_pages_site.py`, dry-run by default), and the
  journal v2 maintenance scripts in their read-only/dry-run modes.

What needs network, credentials or a private checkout:

- `run.py download` and channel enumeration need YouTube access via `yt-dlp`; the
  YouTube Data API helpers additionally need OAuth credentials and spend quota.
- [Transcription](docs/pipeline/transcription.md) uses either an Apple Silicon
  MLX model or the speaker pipeline with Community-1 access or local weights.
- Entity extraction needs `COHERE_API_KEY` and a live SurrealDB; the web interface
  needs the `.[interface]` group and, for chat, a running Ollama.
- Journal maintenance commands (`journal-check`, enrichment, repair, index
  generation) need the sibling `ActiveInferenceJournal` checkout passed explicitly.

---

## ✨ Features

<table>
<tr>
<td width="50%">

### 📥 Download & Transcribe

Enumerate the Active Inference channel from a saved manifest. Download transcripts, audio, and video (cookie-free by default) with rate limiting and resume. Transcribe locally on Apple Silicon or GPU with speaker diarization.

**→** [Download Guide](docs/pipeline/youtube_download.md) · [Transcription Engines](docs/pipeline/transcription.md) · [YouTube Module](docs/pipeline/youtube.md)

</td>
<td width="50%">

### 🌐 Web Interface & Chat

FastAPI SPA with searchable video library, embedded YouTube player, transcript viewer, and category browser. Ollama-powered RAG chat with automatic context retrieval.

**→** [Web Interface](docs/operations/web_interface.md) · [Chat Engine](docs/operations/chat_engine.md)

</td>
</tr>
<tr>
<td>

### 📄 Multi-Format Export

Batch-export to Markdown, JSON, HTML, PDF, and plaintext — each enriched with metadata headers (title, category, series, speakers, duration, URL, views).

**→** [Export Guide](docs/pipeline/export.md)

</td>
<td>

### 🧠 Knowledge Extraction

Cohere AI entity extraction (people, concepts, theories, organizations) and relationship mapping into a SurrealDB knowledge graph.

**→** [RAG Pipeline](docs/operations/rag.md) · [Data & Database](docs/reference/data.md)

</td>
</tr>
</table>

---

## 🚀 Quick Start

```bash
git clone https://github.com/ActiveInferenceInstitute/Journal_Utilities.git
cd Journal_Utilities
uv sync --frozen --extra rag --extra interface --extra export --extra youtube --dev
uv run --frozen python run.py --help
```

The help screen lists commands before you select a pipeline. The environment above matches the [verification workflow](.github/workflows/test.yml). It leaves the platform-specific transcription engines out of the initial install. See the [transcription guide](docs/pipeline/transcription.md) for those options.

Review the `[pipeline]` settings in `config.ini` before running `uv run python run.py` without a subcommand. The default sequence can write exports, run tests and start a web server. For a first local documentation check use `uv run --frozen python run.py gate docs`. Contributors can continue with the [source map](src/README.md) and [maintainer instructions](AGENTS.md).

### Pipeline Commands

```bash
uv run python run.py config          # Show current configuration
uv run python run.py download        # Download from YouTube
uv run python run.py export          # Export transcripts to all enabled formats
uv run python run.py test            # Run the pytest suite
uv run python run.py serve           # Launch web UI at http://localhost:8000
uv run python run.py full            # Full pipeline: download → export
uv run python run.py journal-check   # Read-only journal integrity gate
```

---

## Architecture

```mermaid
graph TB
    subgraph "CLI Layer"
        RUN["run.py — Pipeline Runner"]
        S1["scripts/download_channel.py"]
        S2["scripts/transcribe_missing.py<br/>scripts/transcribe_worklist.py"]
        S3["scripts/scaffold_youtube_courses.py"]
        S4["scripts/validate_journal.py"]
        S5["scripts/speaker_cues.py<br/>scripts/apply_speaker_names.py"]
    end

    subgraph "src/journal_utilities/"
        direction TB
        YT["youtube/<br/>channel · playlist · categorizer"]
        DL["download/<br/>downloader"]
        TR["transcribe/<br/>mlx-whisper · speaker transcription"]
        EX["export/<br/>exporter (5 formats)"]
        DATA["data/<br/>database · importer"]
        RAG["rag/<br/>extractors · graph · models"]
        IF["interface/<br/>app · chat_engine · data_loader"]
        RN["render/<br/>renderer"]
    end

    subgraph "External Services"
        OL["Ollama (LLM)"]
        DB["SurrealDB"]
        CO["Cohere AI"]
        YT_API["YouTube (yt-dlp)"]
    end

    RUN --> EX & IF & DL & S4
    S1 --> YT & DL
    S2 --> TR
    S3 --> RN

    DL --> YT_API
    RAG --> CO & DB
    DATA --> DB
    IF --> OL

    style RUN fill:#e63946,color:#fff
    style IF fill:#457b9d,color:#fff
    style EX fill:#2a9d8f,color:#fff
```

<details>
<summary><strong>Full directory tree</strong></summary>

```
Journal-Utilities/
├── src/journal_utilities/        # Main package
│   ├── youtube/                  #   Channel enumeration, categorizer
│   ├── download/                 #   yt-dlp download engine
│   ├── transcribe/               #   MLX-Whisper + speaker transcription
│   ├── data/                     #   SurrealDB client + Coda importer
│   ├── interface/                #   FastAPI SPA + Ollama chat
│   ├── rag/                      #   Entity extraction pipeline
│   ├── render/                   #   Course scaffolding
│   ├── export/                   #   Multi-format transcript export
│   ├── ingest/                   #   Channel enumeration/scaffold ingest helpers
│   ├── site/                     #   Static GitHub Pages site builder
│   ├── llm/                      #   LLM tool integration (placeholder)
│   └── utils/                    #   Shared utilities
├── scripts/                      # CLI tools
├── tests/                        # Pytest suite
├── data/                         # Input, output, database storage
├── docs/                         # Module and workflow guides
├── run.py                        # Pipeline runner
├── config.ini                    # All configuration
└── pyproject.toml                # Python 3.12+
```

</details>

---

## 📚 Documentation

All technical detail lives in `docs/`. The README you're reading is the overview and entry point.
See [`docs/reference/JOURNAL_SCHEMA.md`](docs/reference/JOURNAL_SCHEMA.md) for the ActiveInferenceJournal v2 schema
and [`docs/operations/REFACTOR_READINESS.md`](docs/operations/REFACTOR_READINESS.md) for the refactor pipeline
(`scripts/refactor_journal.py`).

| Guide | What You'll Find |
|-------|------------------|
| [**Configuration**](docs/reference/configuration.md) | `config.ini` sections, environment variables, pipeline step control |
| [**YouTube**](docs/pipeline/youtube.md) | Channel enumeration, playlist parsing, title categorization |
| [**Download**](docs/pipeline/youtube_download.md) | Cookie auth, 403 troubleshooting, download strategies |
| [**Transcription**](docs/pipeline/transcription.md) | MLX-Whisper (Mac), speaker transcription (CPU/CUDA), model selection |
| [**Subtitles → Translations**](docs/pipeline/translation.md) | Hosted OpenRouter subtitle translation |
| [**Export**](docs/pipeline/export.md) | Format details, metadata enrichment, library API |
| [**Web Interface**](docs/operations/web_interface.md) | API endpoints, SPA frontend, development server |
| [**Chat Engine**](docs/operations/chat_engine.md) | Ollama RAG, prompt engineering, model auto-discovery |
| [**RAG & Graph**](docs/operations/rag.md) | Cohere extraction, entity schema, knowledge graph |
| [**Data & Database**](docs/reference/data.md) | SurrealDB schema, Coda import, audit trails |
| [**Render**](docs/pipeline/render.md) | Playlist → course scaffolding, `module.md` format |
| [**Site**](docs/operations/site.md) | Static GitHub Pages bundle, URL contract, sitemap |
| [**M3 Ingest**](docs/pipeline/m3-ingest.md) | Weekly channel enumeration, scaffold, reconciliation |
| [**Privacy**](docs/reference/privacy.md) | Processing boundaries, API usage, retention |
| [**Gate & CI**](docs/RUN_GUIDE.md) | `run.py gate` arms, environment, measured wall time |
| [**Agent Guide**](AGENTS.md) | Architecture, code patterns, agent development rules |

---

## 🧪 Testing

```bash
uv run python run.py gate            # lint, format, types, tests, docs, gnn
uv run python run.py gate test-full  # everything on this host, with coverage
uv run python run.py journal-check   # Journal corpus integrity gate
```

The gate is one entry point with separately runnable arms; CI calls the same
commands. Test counts and per-arm wall time are measured, not typed: see
[`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md) and the generated
[`docs/_generated/gate-arms.md`](docs/_generated/gate-arms.md).

## Journal v2 maintenance

Journal-Utilities is the code-side source of truth for the generated
ActiveInferenceJournal layout. The maintenance sequence is explicit and safe to
repeat:

```bash
uv run python scripts/enrich_metadata.py --journal ../ActiveInferenceJournal
uv run python scripts/enrich_metadata.py --journal ../ActiveInferenceJournal --apply
uv run python scripts/repair_split_transcripts.py --journal ../ActiveInferenceJournal --utilities .
uv run python scripts/generate_journal_indexes.py --journal ../ActiveInferenceJournal
uv run python run.py journal-check
```

Enrichment is dry-run by default; only the command with `--apply` writes metadata.
The final `journal-check` command is read-only and blocks handoff when metadata,
indexes, transcript identities, duplicate handling, coverage, or the `main`
branch's no-audio/no-credentials boundary is inconsistent.

## Transcription & speaker naming

Journal transcripts follow a **raw vs derived** design (see
[`docs/reference/JOURNAL_SCHEMA.md`](docs/reference/JOURNAL_SCHEMA.md)): `transcript.json` is the
immutable raw diarization (`SPEAKER_NN` labels, never rewritten),
human speaker names live only in `metadata.json` `parts[].speakers`, and
`transcript.txt` is regenerated from the two. Private/unlisted videos are
never transcribed. Review the [model sources and device options](docs/pipeline/transcription.md)
before running inference. The example uses CUDA. For Apple Silicon CPU inference,
append `--device cpu --compute-type int8` to the run command.

```bash
# corpus status: diarized / captions-only / excluded / scheduled
uv run python scripts/transcription_status.py

# Speaker transcription for items missing transcripts (resumable)
uv run --frozen python scripts/transcribe_worklist.py   # plan
uv run --frozen --python 3.14 --extra transcribe python scripts/transcribe_worklist.py --run

# identify speakers: timestamped YouTube links per SPEAKER_NN
uv run python scripts/speaker_cues.py                   # items still needing names
uv run python scripts/speaker_cues.py --item TextbookGroup/Namjoshi2026/Cohort_1/Session_024

# record parts[].speakers in the item's metadata.json, then regenerate transcript.txt
uv run python scripts/apply_speaker_names.py --item <item> --apply
```

## 🔧 Environment

Set the variables for the operations you use in `.env`.

| Variable | Purpose |
|----------|---------|
| `HUGGINGFACE_TOKEN` or `HF_TOKEN` | Worklist access to Community-1 when a local diarization directory is unavailable |
| `COHERE_API_KEY` | Entity extraction (RAG) |
| `CODA_API_TOKEN` | Coda session data |
| `OLLAMA_MODEL` | Chat model (default: `gemma3:4b`) |
| `OLLAMA_BASE_URL` | Ollama API URL (default: `http://localhost:11434`) |

---

## 🤝 Contributing

See [**CONTRIBUTING.md**](CONTRIBUTING.md) for the dev setup, gate workflow, and
pull-request process. Security and cookie-handling policy: [**SECURITY.md**](SECURITY.md).
If you use or build on this work, please cite it — see [**CITATION.cff**](CITATION.cff).

---

<div align="center">

### 🙏 Acknowledgements

WhisperX pipeline & SurrealDB — Holly Grimm @hollygrimm (2024)
YouTube download & local Whisper — 2025–2026
AssemblyAI scripts — Dave Douglass (2022)

</div>

## InstituteOS sidecar

This repository carries a committed [`.aii/`](.aii/README.md) sidecar with curated
InstituteOS metadata (`aii-sidecar/v1`): category, maturity, ecosystem relations,
key artifacts, provenance, and portable tasks. It is read by
InstituteOS tooling and
does not affect the project's build or runtime.

## Methods manuscript

[From Public Video to a Traceable Transcript Corpus](docs/manuscript/README.md) includes the paper source and reproducible PDF build.

## Active Inference Skills

See the [repository skill bundle](skills/README.md) for portable procedures, their source revisions, and installation instructions.
