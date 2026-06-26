/**
 * IngestForm — Manual article submission form.
 * Allows users to paste article URLs and content for pipeline processing.
 */

"use client";

import { useState } from "react";
import type { IngestRequest } from "@/lib/types";
import { ingestArticle } from "@/lib/api";

interface IngestFormProps {
  onSessionStart: (sessionId: string) => void;
  isProcessing: boolean;
}

export default function IngestForm({ onSessionStart, isProcessing }: IngestFormProps) {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [sourceType, setSourceType] = useState("manual");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim() || !content.trim()) return;

    setIsSubmitting(true);
    setError(null);

    try {
      const request: IngestRequest = {
        url: url.trim(),
        title: title.trim() || undefined,
        content: content.trim(),
        source_type: sourceType,
      };

      const response = await ingestArticle(request);

      if (response.is_duplicate) {
        setError(`Duplicate detected (${response.duplicate_type})`);
      } else {
        onSessionStart(response.session_id);
        // Don't clear form — let user see what they submitted
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleClear = () => {
    setUrl("");
    setTitle("");
    setContent("");
    setError(null);
  };

  return (
    <div className="border-t border-white/[0.06] bg-[#0a0a0f]/60 backdrop-blur-xl">
      <form onSubmit={handleSubmit} className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <span className="text-sm">📥</span>
          <h3 className="text-xs font-semibold text-white/60 uppercase tracking-wider">
            Submit Article
          </h3>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-[1fr_1fr_auto] gap-3">
          {/* URL + Title Row */}
          <div className="flex gap-2">
            <input
              id="article-url"
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Article URL"
              required
              className="flex-1 px-3 py-2 text-sm bg-white/[0.04] border border-white/[0.08] rounded-lg
                         text-white/90 placeholder:text-white/25 focus:outline-none focus:border-indigo-500/50
                         focus:ring-1 focus:ring-indigo-500/20 transition-all"
            />
            <input
              id="article-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title (optional)"
              className="w-48 px-3 py-2 text-sm bg-white/[0.04] border border-white/[0.08] rounded-lg
                         text-white/90 placeholder:text-white/25 focus:outline-none focus:border-indigo-500/50
                         focus:ring-1 focus:ring-indigo-500/20 transition-all hidden md:block"
            />
          </div>

          {/* Content Input */}
          <textarea
            id="article-content"
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Paste article content here..."
            required
            rows={1}
            className="px-3 py-2 text-sm bg-white/[0.04] border border-white/[0.08] rounded-lg
                       text-white/90 placeholder:text-white/25 focus:outline-none focus:border-indigo-500/50
                       focus:ring-1 focus:ring-indigo-500/20 transition-all resize-none"
          />

          {/* Actions */}
          <div className="flex gap-2">
            <select
              id="source-type"
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}
              className="px-3 py-2 text-sm bg-white/[0.04] border border-white/[0.08] rounded-lg
                         text-white/70 focus:outline-none focus:border-indigo-500/50 transition-all
                         hidden lg:block"
            >
              <option value="manual">Manual</option>
              <option value="rss">RSS</option>
              <option value="blog">Blog</option>
              <option value="social">Social</option>
            </select>

            <button
              id="submit-article"
              type="submit"
              disabled={isSubmitting || isProcessing || !url.trim() || !content.trim()}
              className="px-5 py-2 text-sm font-medium rounded-lg transition-all
                         bg-gradient-to-r from-indigo-600 to-violet-600
                         hover:from-indigo-500 hover:to-violet-500
                         disabled:opacity-30 disabled:cursor-not-allowed
                         text-white shadow-lg shadow-indigo-500/20
                         hover:shadow-indigo-500/40 active:scale-[0.98]"
            >
              {isSubmitting ? (
                <span className="flex items-center gap-2">
                  <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                  Processing
                </span>
              ) : (
                "Analyze"
              )}
            </button>

            <button
              type="button"
              onClick={handleClear}
              className="px-3 py-2 text-sm text-white/40 hover:text-white/70
                         border border-white/[0.06] rounded-lg hover:border-white/[0.12]
                         transition-all"
            >
              Clear
            </button>
          </div>
        </div>

        {/* Error Display */}
        {error && (
          <div className="mt-2 px-3 py-2 text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg animate-fade-in">
            ⚠️ {error}
          </div>
        )}
      </form>
    </div>
  );
}
