# Chat Engine & RAG

The **Chat Engine** (`src/journal_utilities/interface/chat_engine.py`) powers the interactive Q&A feature in the web interface. It combines local LLM inference (via Ollama) with Retrieval-Augmented Generation (RAG) over the downloaded YouTube transcripts.

## Architecture

1. **Search Index**: An in-memory token-IDF search index (`src/journal_utilities/interface/data_loader.py`) loads all available transcripts.
2. **Context Retrieval**: When a user asks a question, the engine retrieves the top 3 most relevant transcript chunks (≈ 2600 chars each — `CHAT_MAX_CONTEXT // 3`).
3. **Prompt Construction**: The retained history is system prompt + bounded recent turns; the retrieved RAG context is prepended to the current user message for that request only and is not stored in history. Total history characters are capped by `CHAT_MAX_HISTORY_CHARS` and the last `CHAT_MAX_HISTORY` turns are kept.
4. **Inference**: The engine communicates with a local Ollama instance to generate the response. Non-streaming and streaming calls both check HTTP status and Ollama `error` payloads; failures surface an error (an SSE `error` event when streaming) and do not add the failed turn to history.
5. **Streaming**: Responses are streamed to the frontend via Server-Sent Events (SSE) for a real-time experience. The server issues unguessable session IDs instead of trusting a client-generated session key.

### RAG Data Flow

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant E as Chat Engine
    participant S as Search Index
    participant LLM as Ollama

    U->>FE: Sends Message
    FE->>API: POST /api/chat
    API->>E: chat_stream(query)
    E->>S: search(query)
    S-->>E: Top 3 Transcripts
    E->>E: Prepend context to current turn
    E->>LLM: Stream Response
    LLM-->>FE: SSE Tokens
    FE-->>U: Updates UI
```

## Configuration

The Chat Engine is configured via environment variables or `config.ini`:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | URL of the local Ollama instance |
| `OLLAMA_MODEL` | `gemma3:4b` | Default model to use (see "Model Selection" below) |
| `CHAT_MAX_CONTEXT` | `8000` | Max characters of transcript context to inject |
| `CHAT_MAX_HISTORY` | `10` | Max number of previous messages to keep in history |
| `CHAT_MAX_HISTORY_CHARS` | `32000` | Max total characters of retained prompt history sent to Ollama |
| `CHAT_MAX_SESSIONS` | `200` | Max number of in-memory chat sessions |

## Smart Model Selection

The engine includes robust logic to select the best available model:

1. **Configured Model**: Tries `OLLAMA_MODEL` first.
2. **Auto-Discovery**: If the configured model is missing, it queries `GET /api/tags` from Ollama.
3. **Heuristic Fallback**: It searches the available models for known chat-capable families (e.g., `gemma`, `llama`, `mistral`, `qwen`, `deepseek`) and selects the best candidate.
4. **Safety Net**: Falls back to the very first available model if no chat-specific model is identified.

**Default Model**: `gemma3:4b` is chosen for its excellent balance of speed and reasoning capability on consumer hardware.

## Running Ollama

You must have Ollama running locally:

```bash
# Install Ollama (macOS/Linux)
curl -fsSL https://ollama.com/install.sh | sh

# Serve the API
ollama serve
```

**Recommended Models:**

```bash
ollama pull gemma3:4b
ollama pull llama3.2
ollama pull mistral
```

## Testing

The Chat Engine is tested with **real methods** wherever possible. Unit tests exercise the prompt construction, context retrieval, and model selection logic without requiring a running Ollama instance, while live browser verification covers the full chat flow.

```bash
# Run unit tests
python -m pytest tests/journal_utilities/test_chat_engine.py

# Live verification
python run.py serve
# Open browser to http://localhost:8000 -> Chat tab
```
