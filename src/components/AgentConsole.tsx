/**
 * AgentConsole — Live agent reasoning stream.
 *
 * Displays a scrolling log of agent thoughts with:
 * - Color-coded entries by agent type
 * - Timestamp, agent name, action description
 * - Confidence score progress bars
 * - Expandable detail payloads
 * - Auto-scroll with "pinned" toggle
 * - Smooth entry animations
 */

"use client";

import { useEffect, useRef, useState } from "react";
import type { AgentThought, AgentType } from "@/lib/types";
import { AGENT_CONFIG } from "@/lib/types";

interface AgentConsoleProps {
  thoughts: AgentThought[];
}

export default function AgentConsole({ thoughts }: AgentConsoleProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [autoScroll, setAutoScroll] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  // Auto-scroll to bottom on new thoughts
  useEffect(() => {
    if (autoScroll && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [thoughts, autoScroll]);

  // Detect manual scroll to disable auto-scroll
  const handleScroll = () => {
    if (!scrollRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = scrollRef.current;
    const isAtBottom = scrollHeight - scrollTop - clientHeight < 50;
    setAutoScroll(isAtBottom);
  };

  const formatTime = (timestamp: number) => {
    if (!timestamp) return "--:--:--";
    const date = new Date(timestamp * 1000);
    return date.toLocaleTimeString("en-US", {
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-2">
          <span className="text-sm">🧠</span>
          <h2 className="text-xs font-semibold text-white/60 uppercase tracking-wider">
            Agent Reasoning
          </h2>
          <span className="px-2 py-0.5 text-[10px] font-mono text-white/30 bg-white/[0.04] rounded-full">
            {thoughts.length}
          </span>
        </div>
        <button
          onClick={() => setAutoScroll(!autoScroll)}
          className={`text-[10px] px-2 py-1 rounded transition-all
            ${autoScroll
              ? "text-emerald-400 bg-emerald-500/10 border border-emerald-500/20"
              : "text-white/30 bg-white/[0.04] border border-white/[0.06]"
            }`}
        >
          {autoScroll ? "AUTO-SCROLL" : "SCROLL PAUSED"}
        </button>
      </div>

      {/* Scroll Container */}
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto custom-scrollbar p-3 space-y-1.5"
      >
        {thoughts.length === 0 ? (
          <div className="flex items-center justify-center h-full text-white/20 text-sm">
            <div className="text-center">
              <p className="text-2xl mb-2">🔇</p>
              <p>Waiting for pipeline events...</p>
              <p className="text-xs mt-1">Submit an article to begin</p>
            </div>
          </div>
        ) : (
          thoughts.map((thought) => (
            <ThoughtEntry
              key={thought.id}
              thought={thought}
              isExpanded={expandedId === thought.id}
              onToggle={() =>
                setExpandedId(expandedId === thought.id ? null : thought.id)
              }
              formatTime={formatTime}
            />
          ))
        )}
      </div>
    </div>
  );
}

// ── Individual Thought Entry ────────────────────────────

interface ThoughtEntryProps {
  thought: AgentThought;
  isExpanded: boolean;
  onToggle: () => void;
  formatTime: (ts: number) => string;
}

function ThoughtEntry({ thought, isExpanded, onToggle, formatTime }: ThoughtEntryProps) {
  const config = AGENT_CONFIG[thought.agent] || AGENT_CONFIG.system;
  const hasData = thought.data && Object.keys(thought.data).length > 1;

  return (
    <div
      className={`group rounded-lg border transition-all duration-200 animate-slide-up
        ${config.bgColor} hover:border-white/[0.12] cursor-pointer`}
      onClick={onToggle}
    >
      <div className="px-3 py-2">
        {/* Top row: time + agent + action */}
        <div className="flex items-start gap-2">
          <span className="text-[10px] font-mono text-white/20 mt-0.5 shrink-0">
            {formatTime(thought.timestamp)}
          </span>
          <span className="text-sm shrink-0">{config.emoji}</span>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <span className={`text-xs font-semibold ${config.color}`}>
                {config.label}
              </span>
              <span className="text-[10px] text-white/20">›</span>
              <span className="text-xs text-white/50 truncate">
                {thought.action.replace(/_/g, " ")}
              </span>
            </div>
            <p className="text-xs text-white/40 mt-0.5 leading-relaxed line-clamp-2">
              {thought.detail}
            </p>
          </div>

          {/* Confidence Badge */}
          {thought.confidence !== null && thought.confidence !== undefined && (
            <div className="shrink-0 flex items-center gap-1.5">
              <div className="w-16 h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500
                    ${thought.confidence >= 0.7
                      ? "bg-gradient-to-r from-emerald-500 to-emerald-400"
                      : thought.confidence >= 0.4
                        ? "bg-gradient-to-r from-yellow-500 to-amber-400"
                        : "bg-gradient-to-r from-red-500 to-rose-400"
                    }`}
                  style={{ width: `${Math.round(thought.confidence * 100)}%` }}
                />
              </div>
              <span className="text-[10px] font-mono text-white/30">
                {Math.round(thought.confidence * 100)}%
              </span>
            </div>
          )}
        </div>

        {/* Expanded Detail */}
        {isExpanded && hasData && (
          <div className="mt-2 pt-2 border-t border-white/[0.06]">
            <pre className="text-[10px] text-white/30 font-mono overflow-x-auto whitespace-pre-wrap">
              {JSON.stringify(thought.data, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
