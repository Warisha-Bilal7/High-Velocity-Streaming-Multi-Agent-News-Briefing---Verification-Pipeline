/**
 * BriefingViewport — Real-time verified briefing display.
 *
 * Renders streamed markdown tokens with:
 * - Live typing cursor animation
 * - Rendered markdown output
 * - Copy to clipboard action
 * - Empty state prompts
 */

"use client";

import { useRef, useEffect, useState } from "react";
import type { PipelinePhase } from "@/lib/types";

interface BriefingViewportProps {
  markdown: string;
  pipelinePhase: PipelinePhase;
  confidence?: number;
}

export default function BriefingViewport({ markdown, pipelinePhase, confidence }: BriefingViewportProps) {
  const contentRef = useRef<HTMLDivElement>(null);
  const [copied, setCopied] = useState(false);

  // Auto-scroll during streaming
  useEffect(() => {
    if (contentRef.current && pipelinePhase === "synthesizing") {
      contentRef.current.scrollTop = contentRef.current.scrollHeight;
    }
  }, [markdown, pipelinePhase]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback for insecure contexts
      const textarea = document.createElement("textarea");
      textarea.value = markdown;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const isStreaming = pipelinePhase === "synthesizing";
  const isComplete = pipelinePhase === "complete";
  const hasContent = markdown.length > 0;

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-2">
          <span className="text-sm">📋</span>
          <h2 className="text-xs font-semibold text-white/60 uppercase tracking-wider">
            Verified Briefing
          </h2>
          {isStreaming && (
            <span className="flex items-center gap-1 px-2 py-0.5 text-[10px] text-cyan-400 bg-cyan-500/10 border border-cyan-500/20 rounded-full animate-pulse">
              <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-ping" />
              STREAMING
            </span>
          )}
          {isComplete && (
            <span className="px-2 py-0.5 text-[10px] text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 rounded-full">
              COMPLETE
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {/* Confidence Badge */}
          {confidence !== undefined && confidence > 0 && (
            <div className="flex items-center gap-1.5 px-2 py-1 rounded-full bg-white/[0.04] border border-white/[0.06]">
              <span className="text-[10px] text-white/40">Confidence:</span>
              <span className={`text-xs font-semibold ${
                confidence >= 0.7 ? "text-emerald-400" :
                confidence >= 0.4 ? "text-amber-400" : "text-red-400"
              }`}>
                {Math.round(confidence * 100)}%
              </span>
            </div>
          )}

          {/* Copy Button */}
          {hasContent && (
            <button
              id="copy-briefing"
              onClick={handleCopy}
              className="flex items-center gap-1 px-2 py-1 text-[10px] text-white/40
                         hover:text-white/70 bg-white/[0.04] border border-white/[0.06]
                         rounded-lg transition-all hover:border-white/[0.12]"
            >
              {copied ? (
                <>
                  <svg className="w-3 h-3 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                  </svg>
                  Copied!
                </>
              ) : (
                <>
                  <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                      d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
                    />
                  </svg>
                  Copy
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Content Area */}
      <div
        ref={contentRef}
        className="flex-1 overflow-y-auto custom-scrollbar p-6"
      >
        {!hasContent ? (
          <div className="flex items-center justify-center h-full text-white/20">
            <div className="text-center max-w-sm">
              <p className="text-4xl mb-4">📰</p>
              <p className="text-sm font-medium mb-2">No briefing yet</p>
              <p className="text-xs text-white/15 leading-relaxed">
                Submit an article below to start the verification pipeline.
                The AI agents will analyze, fact-check, and synthesize a
                verified briefing in real-time.
              </p>
            </div>
          </div>
        ) : (
          <div className="prose prose-invert prose-sm max-w-none
                          prose-headings:text-white/90 prose-headings:font-semibold
                          prose-p:text-white/60 prose-p:leading-relaxed
                          prose-strong:text-white/80
                          prose-li:text-white/60
                          prose-a:text-indigo-400 prose-a:no-underline hover:prose-a:underline
                          prose-code:text-cyan-400 prose-code:bg-white/[0.04] prose-code:px-1 prose-code:rounded
                          prose-hr:border-white/[0.08]
                          prose-blockquote:border-indigo-500/30 prose-blockquote:text-white/50">
            <MarkdownRenderer content={markdown} />
            {isStreaming && (
              <span className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 animate-[cursor-blink_1s_step-end_infinite]" />
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Simple Markdown Renderer ────────────────────────────

function MarkdownRenderer({ content }: { content: string }) {
  // Basic markdown to HTML conversion for real-time rendering
  // Uses dangerouslySetInnerHTML for performance during streaming
  const html = markdownToHtml(content);

  return <div dangerouslySetInnerHTML={{ __html: html }} />;
}

function markdownToHtml(md: string): string {
  let html = md
    // Escape HTML
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    // Headers
    .replace(/^### (.+)$/gm, '<h3>$1</h3>')
    .replace(/^## (.+)$/gm, '<h2>$1</h2>')
    .replace(/^# (.+)$/gm, '<h1>$1</h1>')
    // Bold and Italic
    .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    // Inline code
    .replace(/`(.+?)`/g, '<code>$1</code>')
    // Horizontal rule
    .replace(/^---$/gm, '<hr />')
    // Unordered lists
    .replace(/^- (.+)$/gm, '<li>$1</li>')
    // Links
    .replace(/\[(.+?)\]\((.+?)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    // Line breaks → paragraphs
    .replace(/\n\n/g, '</p><p>')
    .replace(/\n/g, '<br />');

  // Wrap list items (using [\s\S]* instead of .* with s flag for es2017 compat)
  html = html.replace(/(<li>[\s\S]*<\/li>)/g, '<ul>$1</ul>');
  // Clean up nested ul tags
  html = html.replace(/<\/ul>\s*<ul>/g, '');

  return `<p>${html}</p>`;
}
