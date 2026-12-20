import React, { useCallback, useEffect, useState } from 'react';
import {
  Search,
  Clock,
  AlertTriangle,
  FileText,
  Loader2,
  Network,
  Layers,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';
import CitationDrawer from '../components/CitationDrawer';
import RelationshipGraph from '../components/RelationshipGraph';

export default function EvidenceExplorerPage() {
  const { activeCase, activeCaseId } = useCases();
  const { toast } = useToast();

  const [tab, setTab] = useState('chunks'); // chunks | timeline | graph
  const [keyword, setKeyword] = useState('');
  const [category, setCategory] = useState('all');
  const [documentId, setDocumentId] = useState('');
  const [dateFilter, setDateFilter] = useState('');
  const [evidence, setEvidence] = useState({ total: 0, items: [], documents: [] });
  const [timeline, setTimeline] = useState({ total_events: 0, conflict_events: 0, events: [] });
  const [loading, setLoading] = useState(false);
  const [activeCitation, setActiveCitation] = useState(null);

  const loadChunks = useCallback(async () => {
    if (!activeCaseId) return;
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (keyword.trim()) params.set('q', keyword.trim());
      if (category !== 'all') params.set('category', category);
      if (documentId) params.set('document_id', documentId);
      if (dateFilter.trim()) params.set('date', dateFilter.trim());
      const data = await apiRequest(`/api/cases/${activeCaseId}/evidence?${params.toString()}`);
      setEvidence(data);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [activeCaseId, keyword, category, documentId, dateFilter, toast]);

  const loadTimeline = useCallback(async () => {
    if (!activeCaseId) return;
    setLoading(true);
    try {
      const data = await apiRequest(`/api/cases/${activeCaseId}/timeline`);
      setTimeline(data);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [activeCaseId, toast]);

  useEffect(() => {
    if (tab === 'chunks') loadChunks();
    if (tab === 'timeline') loadTimeline();
  }, [tab, activeCaseId, loadChunks, loadTimeline]);

  if (!activeCaseId) {
    return (
      <div className="glass-panel rounded-xl p-10 text-center text-slate-300">
        Select a case to explore extracted evidence, timeline, and relationship graph.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Evidence Explorer</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Case: <span className="text-sky-300 font-medium">{activeCase?.title}</span> · Every item is extracted directly from uploaded records.
          </p>
        </div>

        <div className="flex gap-1.5 bg-obsidian-900 p-1 rounded-lg border border-slate-800">
          {[
            { id: 'chunks', label: 'Evidence Chunks', icon: Layers },
            { id: 'timeline', label: 'Timeline', icon: Clock },
            { id: 'graph', label: 'Relationship Graph', icon: Network },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition ${
                tab === id ? 'bg-sky-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {tab === 'chunks' && (
        <div className="space-y-4">
          {/* Filters */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              loadChunks();
            }}
            className="glass-panel rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3"
          >
            <div className="lg:col-span-2 relative">
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
              <input
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                placeholder="Search keyword in evidence text..."
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500"
              />
            </div>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
            >
              <option value="all">All categories</option>
              <option value="report">Report</option>
              <option value="statement">Statement</option>
              <option value="log">Log</option>
              <option value="email">Email</option>
              <option value="notes">Notes</option>
              <option value="other">Other</option>
            </select>
            <select
              value={documentId}
              onChange={(e) => setDocumentId(e.target.value)}
              className="bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
            >
              <option value="">All documents</option>
              {evidence.documents.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_name}
                </option>
              ))}
            </select>
            <div className="flex gap-2">
              <input
                value={dateFilter}
                onChange={(e) => setDateFilter(e.target.value)}
                placeholder="Date e.g. 2026-03-14"
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white font-mono"
              />
              <button
                type="submit"
                className="px-3 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium shrink-0"
              >
                Filter
              </button>
            </div>
          </form>

          {loading ? (
            <div className="py-16 text-center text-slate-400 text-sm flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin" /> Searching extracted chunks...
            </div>
          ) : evidence.items.length === 0 ? (
            <div className="glass-panel rounded-xl p-10 text-center text-sm text-slate-400">
              No extracted evidence chunks match your filters.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3">
              {evidence.items.map((item) => (
                <div key={item.chunk_id} className="glass-panel rounded-xl p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={() =>
                          setActiveCitation({ ...item, excerpt: item.text.slice(0, 320) })
                        }
                        className="inline-flex items-center gap-1.5 font-medium text-sky-300 hover:underline"
                      >
                        <FileText className="w-3.5 h-3.5" />
                        {item.document_name} · {item.page_label}
                      </button>
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] uppercase">
                        {item.category}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-[10px]">
                        Extracted from document
                      </span>
                    </div>
                    <div className="flex items-center gap-2 text-[11px] font-mono text-slate-400">
                      {item.detected_date && <span>{item.detected_date}</span>}
                      {item.detected_time && <span>{item.detected_time}</span>}
                    </div>
                  </div>
                  <p className="text-xs text-slate-200 leading-relaxed whitespace-pre-wrap line-clamp-5">
                    {item.text}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'timeline' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 glass-panel rounded-xl p-4 text-xs">
            <span className="text-slate-300">
              Showing <strong className="text-white">{timeline.total_events}</strong> normalized chronological events extracted from case documents.
            </span>
            {timeline.conflict_events > 0 && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-500/15 border border-amber-500/40 text-amber-300 font-medium">
                <AlertTriangle className="w-3.5 h-3.5" />
                {timeline.conflict_events} conflicting timestamp event(s) flagged
              </span>
            )}
          </div>

          {loading ? (
            <div className="py-16 text-center text-slate-400 text-sm flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin" /> Extracting timeline chronology...
            </div>
          ) : timeline.events.length === 0 ? (
            <div className="glass-panel rounded-xl p-10 text-center text-sm text-slate-400">
              No dated events extracted in this case yet.
            </div>
          ) : (
            <div className="relative pl-6 border-l border-slate-700 space-y-4">
              {timeline.events.map((ev) => (
                <div key={ev.id} className="relative">
                  <span
                    className={`absolute -left-[29px] top-4 w-3 h-3 rounded-full ring-4 ring-obsidian-950 ${
                      ev.conflict ? 'bg-amber-400' : 'bg-sky-400'
                    }`}
                  />
                  <div
                    className={`glass-panel rounded-xl p-4 space-y-2 ${
                      ev.conflict ? 'border-amber-500/50 bg-amber-950/20' : ''
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-semibold text-sky-300">
                          {ev.display_timestamp}
                        </span>
                        <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-300">
                          Extracted from document
                        </span>
                        {ev.conflict && (
                          <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-amber-500/20 border border-amber-500/40 text-amber-200 font-semibold">
                            <AlertTriangle className="w-3 h-3" /> TIME CONFLICT
                          </span>
                        )}
                      </div>
                      <button
                        onClick={() =>
                          setActiveCitation({
                            ...ev,
                            excerpt: ev.description,
                          })
                        }
                        className="inline-flex items-center gap-1 text-sky-300 hover:underline text-[11px]"
                      >
                        <FileText className="w-3 h-3" />
                        {ev.document_name} · {ev.page_label}
                      </button>
                    </div>
                    <p className="text-xs text-slate-200 leading-relaxed">{ev.description}</p>
                    {ev.conflict_reason && (
                      <div className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded p-2">
                        {ev.conflict_reason}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'graph' && (
        <RelationshipGraph
          caseId={activeCaseId}
          onSelectCitation={(item) => setActiveCitation(item)}
        />
      )}

      <CitationDrawer
        caseId={activeCaseId}
        citation={activeCitation}
        onClose={() => setActiveCitation(null)}
      />
    </div>
  );
}
