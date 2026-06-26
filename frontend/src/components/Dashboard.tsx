/**
 * Dashboard — Main split-panel layout.
 *
 * Orchestrates the entire frontend:
 * - Left panel (40%): AgentConsole — live agent reasoning stream
 * - Right panel (60%): BriefingViewport — real-time markdown briefing
 * - Top: StatusBar — connection + pipeline phase
 * - Bottom: IngestForm — article submission
 */

"use client";

import { useCallback, useState } from "react";
import { useSSE } from "@/hooks/useSSE";
import StatusBar from "./StatusBar";
import AgentConsole from "./AgentConsole";
import BriefingViewport from "./BriefingViewport";
import IngestForm from "./IngestForm";

export default function Dashboard() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"console" | "briefing">("console");

  const {
    agentThoughts,
    briefingChunks,
    pipelinePhase,
    connectionStatus,
    error,
    connect,
    disconnect,
    clearState,
  } = useSSE();

  const handleSessionStart = useCallback(
    (newSessionId: string) => {
      // Clear previous state
      clearState();
      disconnect();

      // Set new session and connect
      setSessionId(newSessionId);
      connect(newSessionId);
    },
    [clearState, disconnect, connect],
  );

  const isProcessing = pipelinePhase !== "idle" && pipelinePhase !== "complete" && pipelinePhase !== "error";

  // Extract confidence from the latest fact-check result
  const latestConfidence = agentThoughts
    .filter((t) => t.agent === "fact_checker" && t.confidence !== null)
    .at(-1)?.confidence;

  return (
    <div className="flex flex-col h-screen bg-[#07070b] text-white overflow-hidden">
      {/* Status Bar */}
      <StatusBar
        connectionStatus={connectionStatus}
        pipelinePhase={pipelinePhase}
        sessionId={sessionId}
        thoughtCount={agentThoughts.length}
      />

      {/* Mobile Tab Switcher */}
      <div className="flex lg:hidden border-b border-white/[0.06]">
        <button
          onClick={() => setActiveTab("console")}
          className={`flex-1 px-4 py-2 text-xs font-medium transition-all
            ${activeTab === "console"
              ? "text-indigo-400 border-b-2 border-indigo-400 bg-indigo-500/5"
              : "text-white/40 hover:text-white/60"
            }`}
        >
          🧠 Agent Console ({agentThoughts.length})
        </button>
        <button
          onClick={() => setActiveTab("briefing")}
          className={`flex-1 px-4 py-2 text-xs font-medium transition-all
            ${activeTab === "briefing"
              ? "text-cyan-400 border-b-2 border-cyan-400 bg-cyan-500/5"
              : "text-white/40 hover:text-white/60"
            }`}
        >
          📋 Briefing {briefingChunks.length > 0 && "•"}
        </button>
      </div>

      {/* Main Content — Split Panel */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left Panel: Agent Console (40%) */}
        <div
          className={`lg:w-[40%] lg:border-r border-white/[0.06] bg-[#0a0a0f]/40
            ${activeTab === "console" ? "flex flex-col w-full" : "hidden lg:flex lg:flex-col"}`}
        >
          <AgentConsole thoughts={agentThoughts} />
        </div>

        {/* Right Panel: Briefing Viewport (60%) */}
        <div
          className={`lg:w-[60%] bg-[#0c0c14]/40
            ${activeTab === "briefing" ? "flex flex-col w-full" : "hidden lg:flex lg:flex-col"}`}
        >
          <BriefingViewport
            markdown={briefingChunks}
            pipelinePhase={pipelinePhase}
            confidence={latestConfidence ?? undefined}
          />
        </div>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="px-4 py-2 text-xs text-red-400 bg-red-500/10 border-t border-red-500/20 animate-fade-in">
          <span className="font-semibold">Error:</span> {error}
        </div>
      )}

      {/* Ingest Form */}
      <IngestForm
        onSessionStart={handleSessionStart}
        isProcessing={isProcessing}
      />
    </div>
  );
}
