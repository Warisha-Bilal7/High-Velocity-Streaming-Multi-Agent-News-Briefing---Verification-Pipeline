-- ╔══════════════════════════════════════════════════════════════╗
-- ║  Initial Migration — News Pipeline Schema                   ║
-- ║  PostgreSQL 16 + pgvector extension                         ║
-- ║  Embedding dimension: 384 (all-MiniLM-L6-v2)               ║
-- ╚══════════════════════════════════════════════════════════════╝

-- ── Extensions ──────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";

-- ── Enum Types ──────────────────────────────────────────────────
CREATE TYPE article_status AS ENUM (
    'ingested',
    'filtered_out',
    'verified',
    'synthesized',
    'failed'
);

CREATE TYPE agent_type AS ENUM (
    'supervisor',
    'filter',
    'fact_checker',
    'synthesis'
);

CREATE TYPE verification_verdict AS ENUM (
    'supported',
    'refuted',
    'insufficient_evidence',
    'error'
);

-- ── Core Tables ─────────────────────────────────────────────────

-- Articles: Raw ingested content with embeddings
CREATE TABLE articles (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    url             TEXT UNIQUE NOT NULL,
    title           TEXT NOT NULL DEFAULT '',
    raw_content     TEXT NOT NULL,
    cleaned_content TEXT,
    source_type     TEXT NOT NULL DEFAULT 'unknown',  -- rss, blog, social
    embedding       vector(384),                       -- all-MiniLM-L6-v2
    content_hash    TEXT NOT NULL,                      -- SHA-256 of raw content
    simhash         BIGINT,                            -- SimHash for near-dupe detection
    entities        JSONB DEFAULT '[]'::jsonb,         -- extracted entities
    status          article_status NOT NULL DEFAULT 'ingested',
    relevance_score FLOAT,
    factuality_score FLOAT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Article Claims: Extracted factual assertions
CREATE TABLE article_claims (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    article_id      UUID NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    claim_text      TEXT NOT NULL,
    claim_type      TEXT DEFAULT 'assertion',           -- assertion, statistic, quote
    entities        JSONB DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Verification Logs: Per-claim verification results
CREATE TABLE verification_logs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    claim_id        UUID NOT NULL REFERENCES article_claims(id) ON DELETE CASCADE,
    verdict         verification_verdict NOT NULL,
    confidence      FLOAT NOT NULL DEFAULT 0.0,        -- 0.0 to 1.0
    evidence        JSONB DEFAULT '[]'::jsonb,         -- [{source, snippet, url}]
    search_queries  JSONB DEFAULT '[]'::jsonb,         -- queries used
    reasoning       TEXT,                               -- LLM reasoning trace
    latency_ms      INTEGER,                            -- tool call duration
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Agent Logs: Full execution trace for observability
CREATE TABLE agent_logs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id      TEXT NOT NULL,                      -- SSE session key
    article_id      UUID REFERENCES articles(id) ON DELETE SET NULL,
    agent           agent_type NOT NULL,
    action          TEXT NOT NULL,                      -- e.g. 'route_to_filter', 'extract_claims'
    payload         JSONB DEFAULT '{}'::jsonb,          -- arbitrary structured data
    confidence      FLOAT,
    duration_ms     INTEGER,
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Briefings: Final synthesized output
CREATE TABLE briefings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id      TEXT NOT NULL,
    title           TEXT NOT NULL,
    markdown_content TEXT NOT NULL,
    summary         TEXT,
    overall_confidence FLOAT NOT NULL DEFAULT 0.0,
    article_count   INTEGER NOT NULL DEFAULT 0,
    metadata        JSONB DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Briefing Sources: M2M join table
CREATE TABLE briefing_sources (
    briefing_id     UUID NOT NULL REFERENCES briefings(id) ON DELETE CASCADE,
    article_id      UUID NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    relevance_rank  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (briefing_id, article_id)
);

-- ── Indexes ─────────────────────────────────────────────────────

-- HNSW vector index for cosine similarity search (semantic dedup + KB lookup)
CREATE INDEX idx_articles_embedding_hnsw
    ON articles
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- B-tree indexes for common query patterns
CREATE INDEX idx_articles_status        ON articles (status);
CREATE INDEX idx_articles_created_at    ON articles (created_at DESC);
CREATE INDEX idx_articles_content_hash  ON articles (content_hash);
CREATE INDEX idx_articles_source_type   ON articles (source_type);

CREATE INDEX idx_article_claims_article ON article_claims (article_id);
CREATE INDEX idx_verification_claim     ON verification_logs (claim_id);

CREATE INDEX idx_agent_logs_session     ON agent_logs (session_id, created_at DESC);
CREATE INDEX idx_agent_logs_article     ON agent_logs (article_id);

CREATE INDEX idx_briefings_session      ON briefings (session_id);
CREATE INDEX idx_briefings_created_at   ON briefings (created_at DESC);

-- GIN index for JSONB entity queries
CREATE INDEX idx_articles_entities      ON articles USING GIN (entities);

-- ── Trigger: auto-update updated_at ─────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_articles_updated_at
    BEFORE UPDATE ON articles
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
