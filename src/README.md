# Source Code (`src/`)

This directory contains the [journal_utilities package](journal_utilities/README.md). The [root launcher](../run.py) selects a pipeline and loads its configuration.

## Package map

**Unified Transcription, RAG, and Course Scaffolding Pipeline**

Local transcription of YouTube videos, entity extraction via Cohere (RAG), playlist enumeration, and course scaffolding.

- `data/` - Database and file organization
- `download/` - YouTube transcript, audio, and video downloading
- `transcribe/` - Speaker transcription (CPU or CUDA) and MLX (Apple Silicon)
- `rag/` - Entity extraction and graph construction
- `export/` - Multi-format transcript export (plaintext, PDF, Markdown, JSON, HTML)
- `interface/` - Transcription search and browsing
- `llm/` - LLM tool integration
- `youtube/` - YouTube API and playlist management
- `render/` - Course scaffolding and markdown generation
- `utils/` - Shared utilities

## Data Flow

```mermaid
graph TD
    Coda[Coda API] -->|JSON| SurrealDB
    YouTube[YouTube API] -->|Metadata| SurrealDB
    MP4 -->|WAV| Speaker[Speaker transcription]
    Speaker -->|Transcription status| SurrealDB
    Speaker -->|Segments and text| Files[Transcript files]
    SurrealDB -->|Transcripts| Cohere[Cohere AI]
    Cohere -->|Entities| Graph[SurrealDB Graph]
    SurrealDB -->|Transcripts| Export[Export Module]
    Export -->|Plaintext/PDF/MD/JSON/HTML| Output[data/export/]

    Playlists --> Enumerate
    Enumerate --> Download
    Download --> Scaffold
    Scaffold --> ModuleMD[module.md]
```

## Check the source tree

From the repository root, follow the [environment instructions](../docs/RUN_GUIDE.md) and inspect the launcher before choosing a workflow.

```bash
uv run --frozen python run.py --help
uv run --frozen python run.py gate docs
```

- [Transcription](../docs/pipeline/transcription.md) covers platform-specific speech models.
- [Knowledge extraction](../docs/operations/rag.md) covers data services and their prerequisites.
- [Maintenance guidance](AGENTS.md) explains how to validate a change without modifying the corpus.
