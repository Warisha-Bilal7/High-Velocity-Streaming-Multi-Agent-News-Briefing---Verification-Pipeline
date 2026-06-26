/**
 * Custom React hook for Server-Sent Events (SSE) streaming.
 *
 * Manages EventSource lifecycle with auto-reconnect (exponential backoff),
 * splits incoming events by type into separate state channels,
 * and handles cleanup on unmount.
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { AgentThought, ConnectionStatus, PipelineEvent, PipelinePhase, SSEEventType } from "@/lib/types";
import { getStreamUrl } from "@/lib/api";

interface UseSSEOptions {
  maxReconnectAttempts?: number;
  initialReconnectDelay?: number;
}

interface UseSSEReturn {
  agentThoughts: AgentThought[];
  briefingChunks: string;
  pipelinePhase: PipelinePhase;
  connectionStatus: ConnectionStatus;
  error: string | null;
  connect: (sessionId: string) => void;
  disconnect: () => void;
  clearState: () => void;
}

export function useSSE(options: UseSSEOptions = {}): UseSSEReturn {
  const { maxReconnectAttempts = 5, initialReconnectDelay = 1000 } = options;

  const [agentThoughts, setAgentThoughts] = useState<AgentThought[]>([]);
  const [briefingChunks, setBriefingChunks] = useState<string>("");
  const [pipelinePhase, setPipelinePhase] = useState<PipelinePhase>("idle");
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("disconnected");
  const [error, setError] = useState<string | null>(null);

  const eventSourceRef = useRef<EventSource | null>(null);
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimerRef = useRef<NodeJS.Timeout | null>(null);
  const sessionIdRef = useRef<string | null>(null);

  // Unique ID counter for thoughts
  const thoughtCounterRef = useRef(0);

  const handleEvent = useCallback((eventType: SSEEventType, rawData: string) => {
    try {
      const event: PipelineEvent = JSON.parse(rawData);

      switch (eventType) {
        case "agent_thought": {
          const thought: AgentThought = {
            id: `thought-${++thoughtCounterRef.current}`,
            agent: event.agent,
            action: event.action,
            detail: (event.data?.detail as string) || event.action,
            confidence: event.confidence,
            data: event.data,
            timestamp: event.timestamp,
          };
          setAgentThoughts((prev) => [...prev, thought]);

          // Update pipeline phase based on agent
          if (event.agent === "filter") setPipelinePhase("filtering");
          else if (event.agent === "fact_checker") setPipelinePhase("fact_checking");
          else if (event.agent === "synthesis") setPipelinePhase("synthesizing");
          break;
        }

        case "briefing_chunk": {
          const chunk = (event.data?.chunk as string) || "";
          setBriefingChunks((prev) => prev + chunk);
          break;
        }

        case "status": {
          const detail = (event.data?.detail as string) || "";
          const thought: AgentThought = {
            id: `status-${++thoughtCounterRef.current}`,
            agent: event.agent,
            action: event.action,
            detail,
            confidence: event.confidence,
            data: event.data,
            timestamp: event.timestamp,
          };
          setAgentThoughts((prev) => [...prev, thought]);

          if (event.action === "pipeline_complete") {
            setPipelinePhase("complete");
          } else if (event.action === "pipeline_started") {
            setPipelinePhase("ingesting");
          }
          break;
        }

        case "error": {
          const detail = (event.data?.detail as string) || "Unknown error";
          setError(detail);
          setPipelinePhase("error");
          const thought: AgentThought = {
            id: `error-${++thoughtCounterRef.current}`,
            agent: event.agent,
            action: event.action,
            detail,
            confidence: null,
            data: event.data,
            timestamp: event.timestamp,
          };
          setAgentThoughts((prev) => [...prev, thought]);
          break;
        }

        case "done": {
          // Stream complete — no more events
          setConnectionStatus("disconnected");
          break;
        }
      }
    } catch (e) {
      console.error("Failed to parse SSE event:", e, rawData);
    }
  }, []);

  const disconnect = useCallback(() => {
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    reconnectAttemptsRef.current = 0;
    setConnectionStatus("disconnected");
  }, []);

  const connect = useCallback(
    (sessionId: string) => {
      // Clean up existing connection
      disconnect();

      sessionIdRef.current = sessionId;
      setConnectionStatus("connecting");
      setError(null);

      const url = getStreamUrl(sessionId);
      const eventSource = new EventSource(url);
      eventSourceRef.current = eventSource;

      eventSource.onopen = () => {
        setConnectionStatus("connected");
        reconnectAttemptsRef.current = 0;
      };

      // Listen for specific event types
      const eventTypes: SSEEventType[] = [
        "agent_thought",
        "briefing_chunk",
        "status",
        "error",
        "done",
      ];

      for (const type of eventTypes) {
        eventSource.addEventListener(type, (e: MessageEvent) => {
          handleEvent(type, e.data);
        });
      }

      // Fallback for untyped messages
      eventSource.onmessage = (e: MessageEvent) => {
        handleEvent("status", e.data);
      };

      eventSource.onerror = () => {
        if (eventSource.readyState === EventSource.CLOSED) {
          setConnectionStatus("disconnected");
          return;
        }

        setConnectionStatus("error");

        // Exponential backoff reconnect
        if (reconnectAttemptsRef.current < maxReconnectAttempts) {
          const delay = initialReconnectDelay * Math.pow(2, reconnectAttemptsRef.current);
          reconnectAttemptsRef.current++;

          reconnectTimerRef.current = setTimeout(() => {
            if (sessionIdRef.current) {
              connect(sessionIdRef.current);
            }
          }, delay);
        } else {
          setError("Connection lost — max reconnect attempts reached");
          disconnect();
        }
      };
    },
    [disconnect, handleEvent, maxReconnectAttempts, initialReconnectDelay],
  );

  const clearState = useCallback(() => {
    setAgentThoughts([]);
    setBriefingChunks("");
    setPipelinePhase("idle");
    setError(null);
    thoughtCounterRef.current = 0;
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return {
    agentThoughts,
    briefingChunks,
    pipelinePhase,
    connectionStatus,
    error,
    connect,
    disconnect,
    clearState,
  };
}
