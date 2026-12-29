# Web Interface (FastAPI + Vanilla JS)

The Journal Utilities **Web Interface** (`src/journal_utilities/interface/`) is a lightweight, responsive Single Page Application (SPA) for browsing the Active Inference video library.

## Features

- **Video Library**: List all videos with thumbnails, durations, and metadata.
- **Search**: Token-based IDF full-text search over video titles, descriptions, and transcripts.
- **Video Detail**: Embedded YouTube player, full transcript viewer, and metadata panel.
- **Chat (RAG)**: Interactive Q&A powered by Ollama and local transcript retrieval.
- **Categories**: Browse videos by series (e.g., "Math Group", "Morphology", "Livestreams") or type.
- **Knowledge Graph**: Visualize relationships between speakers, concepts, and entities (future integration with SurrealDB).

## Architecture

The interface is a FastAPI backend with a vanilla JavaScript SPA that fetches JSON and renders dynamic components:

### Backend (`app.py`)

- **Framework**: FastAPI (async Python)
- **Data Loader**: `src/journal_utilities/interface/data_loader.py` loads the JSON manifest and builds the in-memory search index on startup.
- **API Endpoints**:
  - `GET /api/stats`: Library statistics
  - `GET /api/videos`: List videos by category with pagination. `sort_by=video_id` orders by the record's `id` before pagination. Set `reverse=false` for ascending order.
  - `GET /api/videos/{id}`: Detailed info for a single video
  - `GET /api/transcripts/{id}`: Transcript text for a video
  - `GET /api/audio/{id}`: Stream audio with Range header support
  - `GET /api/categories`: All categories with video counts
  - `GET /api/search`: Full-text search across transcripts
  - `GET /api/chat/status`: Check LLM (Ollama) availability
  - `POST /api/chat`: Send a chat message (non-streaming)
  - `POST /api/chat/stream`: Send a chat message with SSE streaming response
  - `POST /api/chat/clear`: Clear a chat session

### Frontend (`static/`)

- **HTML**: `index.html` (single entry point)
- **CSS**: `styles.css` (custom CSS variables, dark mode default)
- **JavaScript**: `app.js` (tab switching, state management, API calls)
  - **Navigation**: Tab switching between library, video detail, knowledge, and chat views.
  - **Components**: Dynamic DOM creation for video cards, chat bubbles, etc. (all metadata is attribute-safe escaped; video IDs are validated to the canonical 11-character YouTube form).
  - **State**: Central `state` object for current view, search query, and pagination.

### Source Structure

```text
src/journal_utilities/interface/
├── app.py             # FastAPI application entry point
├── chat_engine.py     # RAG logic and Ollama integration
├── data_loader.py     # Loads metrics and search index
└── static/            # Frontend assets (served directly)
    ├── index.html     # Single Page App entry
    ├── styles.css     # CSS variables and dark mode
    └── app.js         # Client-side router and logic
```

### Setup & Running

1. **Install Interface Dependencies**:

    ```bash
    uv pip install -e ".[interface]"
    ```

2. **Start the Server**:

    ```bash
    uv run python run.py serve
    ```

    Or directly:

    ```bash
    uv run uvicorn journal_utilities.interface.app:create_app --factory --reload
    ```

3. **Access**: Open `http://localhost:8000` in your browser.

### Network and chat security

- The server binds `127.0.0.1` by default (`config.ini [interface] host`, or
  `HOST`/`PORT` for `python -m journal_utilities.interface.app`). Set the host
  explicitly only when remote access is intended.
- CORS allows only explicit trusted origins. Configure them with the
  comma-separated `JOURNAL_UI_ALLOWED_ORIGINS` environment variable (wildcard
  `*` is rejected). By default only `http://localhost` and `http://127.0.0.1`
  on the selected service port are trusted. The default port is 8000.
- Model-backed chat POSTs (`/api/chat`, `/api/chat/stream`, `/api/chat/clear`)
  require the `X-Chat-Token` header. The app generates a per-process token and
  injects it into the served SPA as `<meta name="chat-token">`; set
  `JOURNAL_UI_CHAT_TOKEN` to pin an explicit token. Missing or invalid tokens
  return 403 without calling the model or mutating session state.

## Development

The frontend files are served directly from `src/journal_utilities/interface/static/`. Changes to HTML/CSS/JS are reflected immediately on refresh (if running with `--reload` or similar dev server).

**Key Files:**

- `src/journal_utilities/interface/app.py`: Main application logic.
- `src/journal_utilities/interface/static/app.js`: Core frontend logic (routing, rendering).
- `src/journal_utilities/interface/static/index.html`: Base layout.

## Request admission limits

Chat, streaming chat and clear-session requests must be JSON objects with
string `session_id` (default `default`, at most 200 characters), string `message`
(default empty, at most 32000 characters), and boolean `use_rag` (default true).
All chat routes require `Content-Type: application/json` (other media types return
415, blocking cross-origin simple-request form/text bypasses). Chat and streaming
require a nonblank message. Clear validates provided fields but does not require a
message. Malformed JSON or an empty required message returns 400; invalid
shapes/types return 422; byte or field limits return 413 before a provider request
or streaming response starts. The server issues unguessable `chat_…` session IDs
(returned in the JSON response and the `X-Chat-Session-Id` streaming header) rather
than trusting client-chosen session keys.

The application retains at most 387424 body bytes before JSON decoding and
rejects an over-limit chunk before appending it. Streamed bytes are checked even
with missing or understated Content-Length. This does not bound upstream
server/ASGI transport allocations.

Video pagination requires offset >= 0 and limit 1..200. Search requires limit
1..100; internal unlimited search remains available through `limit=None`.

`run.py serve` uses the configured corpus and refuses occupied ports without
terminating another process. Empty configured or `HOST` values bind loopback
(`127.0.0.1`); non-loopback binding is an explicit opt-in. CORS trusts only an
explicit origin allowlist (`CORS_ALLOW_ORIGINS`, defaulting to the local SPA
origins) and never mirrors the request `Host` header. Browser fixtures must use
canonical 11-character YouTube IDs; external thumbnails, fonts and embedded video
still need network access independently of the locally served transcript.
