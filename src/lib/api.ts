/**
 * API client utilities for the News Pipeline backend.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

import type { IngestRequest, IngestResponse, BriefingSummary, BriefingDetail, HealthResponse } from "./types";

/**
 * Submit an article for ingestion and processing.
 */
export async function ingestArticle(request: IngestRequest): Promise<IngestResponse> {
  const response = await fetch(`${API_BASE}/api/v1/ingest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Ingestion failed (${response.status}): ${error}`);
  }

  return response.json();
}

/**
 * List recent briefings.
 */
export async function listBriefings(limit: number = 20): Promise<BriefingSummary[]> {
  const response = await fetch(`${API_BASE}/api/v1/briefings?limit=${limit}`);

  if (!response.ok) {
    throw new Error(`Failed to list briefings (${response.status})`);
  }

  return response.json();
}

/**
 * Get a specific briefing by ID.
 */
export async function getBriefing(briefingId: string): Promise<BriefingDetail> {
  const response = await fetch(`${API_BASE}/api/v1/briefings/${briefingId}`);

  if (!response.ok) {
    throw new Error(`Failed to get briefing (${response.status})`);
  }

  return response.json();
}

/**
 * Check backend health.
 */
export async function checkHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE}/health`);

  if (!response.ok) {
    throw new Error(`Health check failed (${response.status})`);
  }

  return response.json();
}

/**
 * Get the SSE stream URL for a session.
 */
export function getStreamUrl(sessionId: string): string {
  return `${API_BASE}/api/v1/stream?session_id=${encodeURIComponent(sessionId)}`;
}
