import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, FileText, Hash, Calendar, X, Loader2, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';

function highlightExcerpt(fullText, excerpt) {
  if (!fullText) return '';
  if (!excerpt) return fullText;
  const cleanExcerpt = excerpt.replace(/\.\.\.$/, '').trim();
  // Try exact match first, then first 80 chars
  const needles = [cleanExcerpt, cleanExcerpt.slice(0, 120), cleanExcerpt.slice(0, 60)].filter(
    (s) => s && s.length >= 12
  );
  for (const needle of needles) {
    const idx = fullText.toLowerCase().indexOf(needle.toLowerCase());
    if (idx !== -1) {
      const before = fullText.slice(0, idx);
      const match = fullText.slice(idx, idx + needle.length);
      const after = fullText.slice(idx + needle.length);
      return (
        <>
          {before}
          <mark className="bg-amber-500/30 text-amber-100 rounded px-0.5 ring-1 ring-amber-400/50">
            {match}
          </mark>
          {after}
        </>
      );
    }
  }
  return fullText;
}

export default function CitationDrawer({ caseId, citation, onClose }) {
  const [pageData, setPageData] = useState(null);
  const [pageNum, setPageNum] = useState(citation?.page_number || 1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setPageNum(citation?.page_number || 1);
  }, [citation]);

  useEffect(() => {
    if (!caseId || !citation?.document_id) return;
    let active = true;
    setLoading(true);
    setError('');
    apiRequest(`/api/cases/${caseId}/documents/${citation.document_id}/page/${pageNum}`)
      .then((data) => {
        if (active) setPageData(data);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [caseId, citation?.document_id, pageNum]);

  if (!citation) return null;

  return (
    <div className="fixed inset-0 z-[80] flex justify-end bg-black/50 backdrop-blur-[2px]">
      <div className="w-full max-w-xl bg-obsidian-900 border-l border-slate-700/80 h-full flex flex-col shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 p-4 border-b border-slate-800 bg-obsidian-950/60">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-xs text-sky-400 font-medium uppercase tracking-wider">
              <FileText className="w-3.5 h-3.5" />
              Verified Source Citation
            </div>
            <h3 className="mt-1 text-base font-semibold text-white truncate">
              {citation.document_name}
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              {citation.page_label || `p.${citation.page_number}`} · Chunk{' '}
              <span className="font-mono text-slate-300">{citation.chunk_id}</span>
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
            aria-label="Close citation drawer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Metadata strip */}
        <div className="px-4 py-3 bg-obsidian-850 border-b border-slate-800 space-y-1.5 text-xs">
          <div className="flex items-center gap-2 text-slate-300">
            <Hash className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            <span className="text-slate-400">SHA-256:</span>
            <span className="font-mono text-[11px] text-emerald-300 break-all">
              {pageData?.sha256 || citation.sha256 || 'N/A'}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-slate-300">
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5 text-sky-400" />
              Uploaded:{' '}
              {new Date(pageData?.uploaded_at || citation.uploaded_at || Date.now()).toLocaleString()}
            </span>
            {typeof citation.semantic_score === 'number' && (
              <span className="inline-flex items-center gap-1 text-amber-300">
                <ShieldCheck className="w-3.5 h-3.5" />
                Semantic: {citation.semantic_score.toFixed(3)} · BM25: {(citation.bm25_score || 0).toFixed(3)}
              </span>
            )}
          </div>
        </div>

        {/* Cited excerpt highlight box */}
        {citation.excerpt && (
          <div className="mx-4 mt-4 p-3 rounded-lg border border-amber-500/35 bg-amber-500/10">
            <div className="text-[11px] uppercase tracking-wider font-semibold text-amber-300 mb-1">
              Cited Excerpt
            </div>
            <p className="text-xs text-amber-50 leading-relaxed whitespace-pre-wrap">
              {citation.excerpt}
            </p>
          </div>
        )}

        {/* Full page text */}
        <div className="flex-1 overflow-y-auto p-4">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Full Stored Page Content ({pageData?.page_label || `p.${pageNum}`})
            </span>
            {pageData?.page_count > 1 && (
              <div className="flex items-center gap-1.5">
                <button
                  disabled={pageNum <= 1}
                  onClick={() => setPageNum((p) => Math.max(1, p - 1))}
                  className="p-1 rounded border border-slate-700 text-slate-300 disabled:opacity-40 hover:bg-slate-800"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <span className="text-xs text-slate-400 font-mono">
                  {pageNum}/{pageData.page_count}
                </span>
                <button
                  disabled={pageNum >= pageData.page_count}
                  onClick={() => setPageNum((p) => Math.min(pageData.page_count, p + 1))}
                  className="p-1 rounded border border-slate-700 text-slate-300 disabled:opacity-40 hover:bg-slate-800"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

          {loading ? (
            <div className="flex items-center justify-center py-16 text-slate-400 text-sm gap-2">
              <Loader2 className="w-4 h-4 animate-spin" /> Loading stored page text...
            </div>
          ) : error ? (
            <div className="p-3 rounded-lg border border-rose-500/40 bg-rose-950/50 text-rose-300 text-sm">
              {error}
            </div>
          ) : (
            <div className="p-4 rounded-lg border border-slate-800 bg-obsidian-950 text-sm text-slate-200 leading-relaxed whitespace-pre-wrap font-mono text-[12.5px]">
              {pageNum === citation.page_number
                ? highlightExcerpt(pageData?.text, citation.excerpt)
                : pageData?.text}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
