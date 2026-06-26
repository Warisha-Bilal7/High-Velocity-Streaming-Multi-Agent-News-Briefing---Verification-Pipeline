/**
 * StatusBar — Connection status indicator + pipeline phase display.
 * Shows real-time connection health and current processing stage.
 */

"use client";

import type { ConnectionStatus, PipelinePhase } from "@/lib/types";

interface StatusBarProps {
  connectionStatus: ConnectionStatus;
  pipelinePhase: PipelinePhase;
  sessionId: string | null;
  thoughtCount: number;
}

const STATUS_CONFIG: Record<ConnectionStatus, { dot: string; label: string; bg: string }> = {
  disconnected: { dot: "bg-slate-500", label: "Disconnected", bg: "bg-slate-500/10" },
  connecting: { dot: "bg-yellow-500 animate-pulse", label: "Connecting...", bg: "bg-yellow-500/10" },
  connected: { dot: "bg-emerald-500 animate-[pulse-glow_2s_ease-in-out_infinite]", label: "Live", bg: "bg-emerald-500/10" },
  error: { dot: "bg-red-500 animate-pulse", label: "Error", bg: "bg-red-500/10" },
};

const PHASE_LABELS: Record<PipelinePhase, { label: string; emoji: string }> = {
  idle: { label: "Idle", emoji: "⏸️" },
  ingesting: { label: "Ingesting", emoji: "📥" },
  filtering: { label: "Filtering", emoji: "🔍" },
  fact_checking: { label: "Fact-Checking", emoji: "✅" },
  synthesizing: { label: "Synthesizing", emoji: "📝" },
  complete: { label: "Complete", emoji: "🎉" },
  error: { label: "Error", emoji: "❌" },
};

export default function StatusBar({ connectionStatus, pipelinePhase, sessionId, thoughtCount }: StatusBarProps) {
  const status = STATUS_CONFIG[connectionStatus];
  const phase = PHASE_LABELS[pipelinePhase];

  return (
    <div className="flex items-center justify-between px-6 py-3 border-b border-white/[0.06] bg-[#0a0a0f]/80 backdrop-blur-xl">
      {/* Left: Brand */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2">
          <span className="text-lg">⚡</span>
          <h1 className="text-sm font-semibold tracking-wide text-white/90">
            NEWS PIPELINE
          </h1>
        </div>
        <div className="h-4 w-px bg-white/10" />
        <span className="text-xs text-white/40 font-mono">v1.0</span>
      </div>

      {/* Center: Pipeline Phase */}
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-white/[0.04] border border-white/[0.06]">
          <span className="text-sm">{phase.emoji}</span>
          <span className="text-xs font-medium text-white/70">{phase.label}</span>
        </div>
        {thoughtCount > 0 && (
          <span className="text-xs text-white/30 font-mono">
            {thoughtCount} events
          </span>
        )}
      </div>

      {/* Right: Connection Status + Session */}
      <div className="flex items-center gap-4">
        {sessionId && (
          <span className="text-[10px] text-white/20 font-mono hidden lg:block">
            {sessionId.slice(0, 8)}...
          </span>
        )}
        <div className={`flex items-center gap-2 px-3 py-1 rounded-full border border-white/[0.06] ${status.bg}`}>
          <div className={`h-2 w-2 rounded-full ${status.dot}`} />
          <span className="text-xs font-medium text-white/70">{status.label}</span>
        </div>
      </div>
    </div>
  );
}
