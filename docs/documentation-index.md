# Documentation index

Flat index of the long-lived documentation in this repository. The hub is
[`README.md`](README.md); this file is the complete list, and the `docs` gate arm
(`scripts/check_docs_links.py`) fails when a tracked `docs/*.md` file is missing
from it.

## Entry points

| Document | Role |
| --- | --- |
| [`../README.md`](../README.md) | Repository overview and quick start |
| [`../AGENTS.md`](../AGENTS.md) | System reference and agent rules |
| [`../CONTRIBUTING.md`](../CONTRIBUTING.md) | Dev setup, gate workflow, PR process |
| [`README.md`](README.md) | Documentation hub for `docs/` |
| [`AGENTS.md`](AGENTS.md) | Rules for editing this tree |
| [`RUN_GUIDE.md`](RUN_GUIDE.md) | The one gate/CI entry point (`run.py gate`) |

## Pipeline and module guides

- [`youtube.md`](pipeline/youtube.md) — enumeration (`youtube/channel.py`), guarded write path, quota, OAuth ownership
- [`youtube-captions.md`](pipeline/youtube-captions.md) — English WhisperX caption preparation and reviewed uploads
- [`youtube_download.md`](pipeline/youtube_download.md) — `yt-dlp` download engine (`download/downloader.py`)
- [`transcription.md`](pipeline/transcription.md) — Apple Silicon MLX, speaker transcription and model provenance
- [`translation.md`](pipeline/translation.md) — hosted OpenRouter subtitle translation
- [`data.md`](reference/data.md) — data layout, manifests, SurrealDB store
- [`rag.md`](operations/rag.md) — Cohere extraction into the SurrealDB graph
- [`export.md`](pipeline/export.md) — plaintext/PDF/Markdown/JSON/HTML export
- [`release-assets.md`](pipeline/release-assets.md) — release-hosted corpora: deterministic bundles, manifests, fetch/publish
- [`render.md`](pipeline/render.md) — Markdown/HTML rendering and course scaffolding
- [`site.md`](operations/site.md) — static GitHub Pages bundle, URL contract, sitemap
- [`web_interface.md`](operations/web_interface.md) — FastAPI SPA for the library
- [`chat_engine.md`](operations/chat_engine.md) — Ollama-powered RAG chat
- [`m3-ingest.md`](pipeline/m3-ingest.md) — weekly enumeration / scaffold / reconciliation
- [`configuration.md`](reference/configuration.md) — `config.ini` and `.env` reference
- [`privacy.md`](reference/privacy.md) — processing boundaries and API usage

## Journal refactor

- [`JOURNAL_SCHEMA.md`](reference/JOURNAL_SCHEMA.md) — canonical schema pointers and pipeline maintenance gate
- [`REFACTOR_READINESS.md`](operations/REFACTOR_READINESS.md) — coverage, local-LLM stack, verification process

## Gates, CI, and generated evidence

- [`RUN_GUIDE.md`](RUN_GUIDE.md) — arms, environment, and how CI calls them
- [`workflows/publishing.md`](workflows/publishing.md) — member migration, canonical artifact digests and offline checks
- [`gate-baseline.json`](gate-baseline.json) — recorded pre-gate readings that `run.py gate report` consumes
- [`_generated/gate-arms.md`](_generated/gate-arms.md) — measured per-arm wall time (generated)
- [`../.github/WORKFLOWS.md`](../.github/WORKFLOWS.md) — workflows, Dependabot, local checks
- [`../.github/GNN.md`](../.github/GNN.md) — what the pinned GNN conformance job parses
- [`../tests/README.md`](../tests/README.md) — test suite layout and categories
- [`../scripts/README.md`](../scripts/README.md) — every CLI script

## Generated documents

These files are written by a script; do not hand-edit them.

| Document | Producer |
| --- | --- |
| [`_generated/gate-arms.md`](_generated/gate-arms.md) | `uv run python run.py gate report` |

## Policy

- [`../SECURITY.md`](../SECURITY.md) — security and cookie-handling policy
- [`../CITATION.cff`](../CITATION.cff) — citation metadata
- [`../TODO.md`](../TODO.md) — backlog and pass records

## Manuscript

- [Source and render instructions](manuscript/README.md)
- [Tracing a five-ID comparison](manuscript/front_coverage.md)
- [Reading strict and default outcomes](manuscript/front_decisions.md)

## Documentation areas

- [Media processing and export](pipeline/README.md)
- [Schema and configuration](reference/README.md)
- [Running and serving](operations/README.md)

## Section sources and maintenance guides

- [Abstract](manuscript/00_abstract.md)
- [Introduction](manuscript/01_introduction.md)
- [Methods](manuscript/02_methods.md)
- [Results and limitations](manuscript/03_results_and_limitations.md)
- [Discussion](manuscript/04_discussion.md)
- [References](manuscript/99_references.md)
- [Manuscript guidance](manuscript/AGENTS.md)
- [LaTeX preamble](manuscript/preamble.md)
- [Running and serving guidance](operations/AGENTS.md)
- [Media processing and export guidance](pipeline/AGENTS.md)
- [Schema and configuration guidance](reference/AGENTS.md)
