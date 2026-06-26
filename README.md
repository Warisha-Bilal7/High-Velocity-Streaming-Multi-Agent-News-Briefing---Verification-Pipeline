# ⚡ High-Velocity Streaming Multi-Agent News Briefing & Verification Pipeline

A production-grade system that ingests high-velocity unstructured text streams, deduplicates content, filters noise, verifies facts through a multi-agent AI pipeline, and streams real-time agent reasoning alongside verified briefings to a web dashboard.

## Architecture

```
Data Sources (RSS/Blog/Social)
        │
        ▼
┌─────────────────────┐
│  FastAPI Ingestion   │──→ Redis/In-Memory Dedup ──→ Drop duplicates
│  POST /api/v1/ingest│
└─────────┬───────────┘
          │
          ▼
┌─────────────────────────────────────────────┐
│         LangGraph Agent Pipeline            │
│                                             │
│  ┌──────────┐     ┌──────────┐              │
│  │Supervisor├────►│  Filter  │              │
│  │ /Router  │◄────┤  Agent   │              │
│  │          │     └──────────┘              │
│  │          │     ┌──────────┐              │
│  │          ├────►│Fact-Check│              │
│  │          │◄────┤  Agent   │              │
│  │          │     └──────────┘              │
│  │          │     ┌──────────┐              │
│  │          ├────►│Synthesis │              │
│  │          │◄────┤  Agent   │              │
│  └──────────┘     └──────────┘              │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌──────────────────────┐    ┌─────────────────┐
│  PostgreSQL+pgvector │    │  SSE Stream      │
│  Articles, Briefings │    │  /api/v1/stream  │
│  Agent Logs, Claims  │    └────────┬────────┘
└──────────────────────┘             │
                                     ▼
                          ┌──────────────────────┐
                          │  Next.js Dashboard    │
                          │  ┌────────┬─────────┐ │
                          │  │ Agent  │Verified │ │
                          │  │Console │Briefing │ │
                          │  └────────┴─────────┘ │
                          └──────────────────────┘
```

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **LLM** | Groq (Llama 3.3 70B) | Free, fast inference |
| **Embeddings** | HuggingFace MiniLM-L6-v2 | Local, free, 384d vectors |
| **Agents** | LangGraph StateGraph | Supervisor-router multi-agent |
| **Backend** | FastAPI (async) | API + SSE streaming |
| **Database** | PostgreSQL + pgvector | Articles, embeddings, HNSW index |
| **Dedup** | Redis / In-Memory | Content deduplication (SHA-256 + SimHash) |
| **Search** | DuckDuckGo | Free web search for fact-checking |
| **Frontend** | Next.js 14 + TypeScript + Tailwind | Real-time dashboard |
| **Streaming** | Server-Sent Events | Live agent thoughts + briefings |

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL 16 (with pgvector extension)
- Redis (optional — in-memory fallback available)

### 1. Backend Setup

```powershell
cd backend

# Run the automated setup script
.\scripts\setup.ps1

# Or set up manually:
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Copy and edit environment
cp .env.example .env
# Edit .env → set GROQ_API_KEY (free at console.groq.com)

# Run database migrations (requires PostgreSQL)
python -m scripts.run_migration

# Start the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

### 3. Open Dashboard

Navigate to **http://localhost:3000** — submit an article URL and watch the agents work!

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/ingest` | POST | Submit article for processing |
| `/api/v1/stream?session_id=X` | GET (SSE) | Stream agent events |
| `/api/v1/briefings` | GET | List stored briefings |
| `/api/v1/briefings/{id}` | GET | Get specific briefing |
| `/health` | GET | System health check |
| `/docs` | GET | Interactive API docs (Swagger) |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GROQ_API_KEY` | ✅ | — | Free API key from console.groq.com |
| `DATABASE_URL` | ⚠️ | `postgresql://pipeline:...` | PostgreSQL connection string |
| `USE_REDIS` | ❌ | `false` | Enable Redis (vs in-memory) |
| `REDIS_URL` | ❌ | `redis://localhost:6379/0` | Redis connection string |
| `RELEVANCE_THRESHOLD` | ❌ | `0.35` | Noise filter threshold |
| `CONFIDENCE_THRESHOLD` | ❌ | `0.6` | Fact-check confidence gate |

## SSE Event Types

The `/api/v1/stream` endpoint emits these event types:

- **`agent_thought`** — Agent node transitions, tool calls, confidence scores
- **`briefing_chunk`** — Incremental markdown tokens from synthesis
- **`status`** — Pipeline phase changes, completion signals
- **`error`** — Pipeline-level errors
- **`done`** — Stream complete

## Database Schema

The system uses 6 tables with a pgvector HNSW index:
- `articles` — Ingested content with 384d embeddings
- `article_claims` — Extracted factual assertions
- `verification_logs` — Per-claim verification results
- `agent_logs` — Full execution trace for observability
- `briefings` — Synthesized markdown briefings
- `briefing_sources` — M2M linking briefings to source articles

## License

MIT
