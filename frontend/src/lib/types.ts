/**
 * TypeScript interfaces for the News Pipeline frontend.
 * Maps to backend Pydantic models and SSE event payloads.
 */

// ── SSE Event Types ────────────────────────────────────

export type SSEEventType =
  | "agent_thought"
  | "briefing_chunk"
  | "status"
  | "error"
  | "heartbeat"
  | "done";

export interface PipelineEvent {
  event_type: SSEEventType;
  agent: AgentType;
  action: string;
  data: Record<string, unknown>;
  confidence: number | null;
  timestamp: number;
  sequence_id: number;
}

// ── Agent Types ────────────────────────────────────────

export type AgentType = "supervisor" | "filter" | "fact_checker" | "synthesis" | "system";

export interface AgentThought {
  id: string;
  agent: AgentType;
  action: string;
  detail: string;
  confidence: number | null;
  data: Record<string, unknown>;
  timestamp: number;
}

// ── API Models ─────────────────────────────────────────

export interface IngestRequest {
  url: string;
  title?: string;
  content: string;
  source_type?: string;
}

export interface IngestResponse {
  article_id: string | null;
  session_id: string;
  is_duplicate: boolean;
  duplicate_type: string | null;
  message: string;
}

export interface BriefingSummary {
  id: string;
  session_id: string;
  title: string;
  summary: string | null;
  overall_confidence: number;
  article_count: number;
  created_at: string;
}

export interface BriefingDetail extends BriefingSummary {
  markdown_content: string;
  metadata: Record<string, unknown>;
}

export interface HealthResponse {
  status: string;
  version: string;
  services: Record<string, string>;
}

// ── UI State Types ─────────────────────────────────────

export type ConnectionStatus = "disconnected" | "connecting" | "connected" | "error";

export type PipelinePhase =
  | "idle"
  | "ingesting"
  | "filtering"
  | "fact_checking"
  | "synthesizing"
  | "complete"
  | "error";

export interface DashboardState {
  connectionStatus: ConnectionStatus;
  pipelinePhase: PipelinePhase;
  sessionId: string | null;
  agentThoughts: AgentThought[];
  briefingMarkdown: string;
  error: string | null;
}

// ── Agent Display Config ───────────────────────────────

export const AGENT_CONFIG: Record<
  AgentType,
  { label: string; emoji: string; color: string; bgColor: string }
> = {
  supervisor: {
    label: "Supervisor",
    emoji: "🧠",
    color: "text-indigo-400",
    bgColor: "bg-indigo-500/10 border-indigo-500/20",
  },
  filter: {
    label: "Filter",
    emoji: "🔍",
    color: "text-amber-400",
    bgColor: "bg-amber-500/10 border-amber-500/20",
  },
  fact_checker: {
    label: "Fact-Checker",
    emoji: "✅",
    color: "text-emerald-400",
    bgColor: "bg-emerald-500/10 border-emerald-500/20",
  },
  synthesis: {
    label: "Synthesis",
    emoji: "📝",
    color: "text-cyan-400",
    bgColor: "bg-cyan-500/10 border-cyan-500/20",
  },
  system: {
    label: "System",
    emoji: "⚙️",
    color: "text-slate-400",
    bgColor: "bg-slate-500/10 border-slate-500/20",
  },
};
