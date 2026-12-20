import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Send,
  Plus,
  Trash2,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  ShieldCheck,
  Loader2,
  FileText,
  Sparkles,
  Info,
  MessageSquare,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';
import { StatementBadge } from '../components/StatusBadge';
import CitationDrawer from '../components/CitationDrawer';
import { SpeechPlaybackBar, VoiceInputButton } from '../components/VoiceControls';

const SUGGESTED_QUESTIONS = [
  'What model and color was the stolen laptop, and who reported it?',
  'Do witness statements contradict each other about the time, jacket, or exit direction?',
  'What does the CCTV footage show in the hallway outside Room 204?',
  'What suspicious email did Dev Kapoor send on 2026-03-14?',
];

export default function ChatPage() {
  const { user, canWrite } = useAuth();
  const { activeCase, activeCaseId } = useCases();
  const { toast } = useToast();

  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState('');
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [useHybrid, setUseHybrid] = useState(true);
  const [sending, setSending] = useState(false);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [expandedRetrieval, setExpandedRetrieval] = useState({});
  const [activeCitation, setActiveCitation] = useState(null);
  const [llmStatus, setLlmStatus] = useState(null);
  const [language, setLanguage] = useState(user?.preferred_language || 'en-US');

  const bottomRef = useRef(null);

  useEffect(() => {
    apiRequest('/health')
      .then((h) => setLlmStatus(h.llm))
      .catch(() => {});
  }, []);

  const loadConversations = useCallback(async () => {
    if (!activeCaseId) {
      setConversations([]);
      setActiveConvId('');
      setMessages([]);
      return;
    }
    try {
      const list = await apiRequest(`/api/cases/${activeCaseId}/conversations`);
      setConversations(list);
      if (list.length > 0 && !list.some((c) => c.id === activeConvId)) {
        setActiveConvId(list[0].id);
      } else if (list.length === 0) {
        setActiveConvId('');
        setMessages([]);
      }
    } catch (err) {
      toast(err.message, 'error');
    }
  }, [activeCaseId, activeConvId, toast]);

  useEffect(() => {
    setActiveConvId('');
    setMessages([]);
    loadConversations();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeCaseId]);

  useEffect(() => {
    if (!activeCaseId || !activeConvId) {
      setMessages([]);
      return;
    }
    let alive = true;
    setLoadingMsgs(true);
    apiRequest(`/api/cases/${activeCaseId}/conversations/${activeConvId}/messages`)
      .then((list) => {
        if (alive) setMessages(list);
      })
      .catch((err) => {
        if (alive) toast(err.message, 'error');
      })
      .finally(() => {
        if (alive) setLoadingMsgs(false);
      });
    return () => {
      alive = false;
    };
  }, [activeCaseId, activeConvId, toast]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const handleNewChat = () => {
    setActiveConvId('');
    setMessages([]);
    setQuestion('');
  };

  const handleDeleteConv = async (convId, e) => {
    e.stopPropagation();
    try {
      await apiRequest(`/api/cases/${activeCaseId}/conversations/${convId}`, { method: 'DELETE' });
      const next = conversations.filter((c) => c.id !== convId);
      setConversations(next);
      if (activeConvId === convId) {
        setActiveConvId(next[0]?.id || '');
      }
      toast('Conversation deleted.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  const handleSend = async (textOverride = null) => {
    const q = (textOverride !== null ? textOverride : question).trim();
    if (!q || !activeCaseId || sending) return;
    if (!canWrite) {
      toast('Reviewers have read-only access and cannot submit new questions.', 'warning');
      return;
    }

    setSending(true);
    if (textOverride === null) setQuestion('');

    try {
      const res = await apiRequest(`/api/cases/${activeCaseId}/ask`, {
        method: 'POST',
        body: {
          question: q,
          conversation_id: activeConvId || null,
          use_hybrid: useHybrid,
        },
      });
      if (!activeConvId) {
        setActiveConvId(res.conversation_id);
        setConversations((prev) => [
          {
            id: res.conversation_id,
            title: res.conversation_title,
            message_count: 2,
            updated_at: new Date().toISOString(),
          },
          ...prev,
        ]);
      }
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      if (res.dropped_citations > 0) {
        toast(`Citation verifier dropped ${res.dropped_citations} unverified LLM citation ID(s).`, 'warning');
      }
    } catch (err) {
      toast(err.message, 'error');
      setQuestion(q);
    } finally {
      setSending(false);
    }
  };

  if (!activeCaseId) {
    return (
      <div className="glass-panel rounded-xl p-10 text-center text-slate-300">
        Please select or create a case to start investigating evidence.
      </div>
    );
  }

  return (
    <div className="flex flex-col lg:flex-row gap-4 h-[calc(100vh-115px)] min-h-[580px]">
      {/* Conversations sidebar */}
      <div className="lg:w-64 shrink-0 glass-panel rounded-xl flex flex-col overflow-hidden max-h-48 lg:max-h-none">
        <div className="p-3 border-b border-slate-800 flex items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Conversations
          </span>
          {canWrite && (
            <button
              onClick={handleNewChat}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-sky-600/20 border border-sky-500/40 text-sky-300 text-xs hover:bg-sky-600/30"
            >
              <Plus className="w-3.5 h-3.5" /> New
            </button>
          )}
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 ? (
            <div className="p-3 text-xs text-slate-500 text-center">No threads yet</div>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => setActiveConvId(c.id)}
                className={`group flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-xs cursor-pointer transition ${
                  c.id === activeConvId
                    ? 'bg-sky-500/15 text-sky-200 border border-sky-500/30'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent'
                }`}
              >
                <span className="truncate flex items-center gap-1.5">
                  <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-70" />
                  {c.title}
                </span>
                {canWrite && (
                  <button
                    onClick={(e) => handleDeleteConv(c.id, e)}
                    className="opacity-0 group-hover:opacity-100 text-slate-500 hover:text-rose-400"
                    title="Delete thread"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main chat pane */}
      <div className="flex-1 glass-panel rounded-xl flex flex-col overflow-hidden min-w-0">
        {/* Top bar */}
        <div className="px-4 py-3 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 bg-obsidian-950/60">
          <div className="min-w-0">
            <h1 className="text-sm font-semibold text-white truncate">
              AI Investigation Chat — {activeCase?.title}
            </h1>
            <p className="text-[11px] text-slate-400">
              Strict case isolation active · Hard abstention guard · Verified citations only
            </p>
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={useHybrid}
              onChange={(e) => setUseHybrid(e.target.checked)}
              className="rounded accent-sky-500"
            />
            Hybrid (Semantic + BM25)
          </label>
        </div>

        {/* Retrieval-only mode honest banner */}
        {llmStatus && !llmStatus.configured && (
          <div className="px-4 py-2 bg-amber-500/15 border-b border-amber-500/35 text-xs text-amber-200 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
            <span>
              <strong>RETRIEVAL-ONLY MODE:</strong> No <code>LLM_API_KEY</code> configured. Returning verified retrieved excerpts & citations directly without AI generation.
            </span>
          </div>
        )}

        {/* Message feed */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {loadingMsgs ? (
            <div className="flex items-center justify-center py-20 text-slate-400 gap-2 text-sm">
              <Loader2 className="w-4 h-4 animate-spin" /> Loading conversation history...
            </div>
          ) : messages.length === 0 ? (
            <div className="max-w-2xl mx-auto py-8 text-center">
              <Sparkles className="w-9 h-9 text-sky-400 mx-auto mb-3 opacity-80" />
              <h2 className="text-base font-semibold text-white">Ask a question across this case's evidence</h2>
              <p className="text-xs text-slate-400 mt-1 mb-6">
                Follow-up questions use conversation context. Unanswerable questions trigger hard abstention.
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                {SUGGESTED_QUESTIONS.map((sq) => (
                  <button
                    key={sq}
                    disabled={!canWrite}
                    onClick={() => handleSend(sq)}
                    className="p-3 rounded-lg border border-slate-700/80 bg-obsidian-950/70 hover:border-sky-500/50 hover:bg-slate-900 text-xs text-slate-300 transition disabled:opacity-50"
                  >
                    {sq}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              if (msg.role === 'user') {
                return (
                  <div key={msg.id} className="flex justify-end">
                    <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-sky-600/25 border border-sky-500/40 px-4 py-2.5 text-sm text-sky-50">
                      {msg.content}
                    </div>
                  </div>
                );
              }

              const isExpanded = !!expandedRetrieval[msg.id];
              const stmts = msg.statements || [];
              const speechText = stmts.length > 0 ? stmts.map((s) => s.text).join('. ') : msg.content;

              return (
                <div key={msg.id} className="flex justify-start">
                  <div className="w-full max-w-[92%] rounded-2xl rounded-tl-sm bg-obsidian-950/90 border border-slate-800 p-4 shadow-lg">
                    {/* Mode header */}
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-3 pb-2 border-b border-slate-800/80 text-[11px]">
                      <div className="flex items-center gap-2">
                        {msg.abstained ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-500/15 border border-rose-500/35 text-rose-300 font-medium">
                            <AlertTriangle className="w-3 h-3" /> Abstained — Insufficient Evidence
                          </span>
                        ) : msg.mode === 'retrieval_only' ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/35 text-amber-200 font-medium">
                            <Info className="w-3 h-3" /> Retrieval-Only Excerpts
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 font-medium">
                            <ShieldCheck className="w-3 h-3" /> Verified Grounded Answer
                          </span>
                        )}
                      </div>
                      <span className="text-slate-500 font-mono">
                        {msg.latency_ms ? `${Math.round(msg.latency_ms)} ms` : ''}
                      </span>
                    </div>

                    {/* Rewritten standalone query note */}
                    {msg.retrieval?.was_rewritten && msg.standalone_query && (
                      <div className="mb-3 text-[11px] text-slate-400 italic">
                        Follow-up rewritten for retrieval:{' '}
                        <span className="text-slate-300">"{msg.standalone_query}"</span>
                      </div>
                    )}

                    {/* Statements with badges & clickable citation chips */}
                    <div className="space-y-3">
                      {stmts.map((s, idx) => (
                        <div
                          key={idx}
                          className="p-3 rounded-lg bg-slate-900/60 border border-slate-800/80 space-y-2"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <StatementBadge type={s.type} />
                            {s.downgraded_from_fact && (
                              <span className="text-[10px] text-amber-300 italic">
                                (downgraded from fact — missing valid citation)
                              </span>
                            )}
                          </div>
                          <p className="text-sm text-slate-100 leading-relaxed whitespace-pre-wrap">
                            {s.text}
                          </p>
                          {s.citations && s.citations.length > 0 && (
                            <div className="flex flex-wrap gap-1.5 pt-1">
                              {s.citations.map((cit) => (
                                <button
                                  key={cit.chunk_id}
                                  onClick={() => setActiveCitation(cit)}
                                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-sky-500/10 hover:bg-sky-500/20 border border-sky-500/35 text-[11px] font-medium text-sky-300 transition"
                                >
                                  <FileText className="w-3 h-3" />
                                  {cit.document_name} · {cit.page_label || `p.${cit.page_number}`}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>

                    {/* TTS playback controls */}
                    <SpeechPlaybackBar text={speechText} language={language} />

                    {/* Collapsible Retrieval Details */}
                    {msg.retrieval && (
                      <div className="mt-3 pt-2 border-t border-slate-800/80">
                        <button
                          onClick={() =>
                            setExpandedRetrieval((prev) => ({ ...prev, [msg.id]: !isExpanded }))
                          }
                          className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400 hover:text-sky-300 transition"
                        >
                          {isExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                          Retrieval details ({msg.retrieval.hit_count} chunks · best sim{' '}
                          {msg.retrieval.best_semantic_score?.toFixed(3)} vs min{' '}
                          {msg.retrieval.min_similarity_threshold})
                        </button>

                        {isExpanded && (
                          <div className="mt-2.5 space-y-2 text-[11px]">
                            {msg.retrieval.abstention_reason && (
                              <div className="p-2 rounded bg-rose-950/50 border border-rose-500/30 text-rose-200">
                                Hard Abstention Guard: {msg.retrieval.abstention_reason}
                              </div>
                            )}
                            {msg.retrieval.llm_error && (
                              <div className="p-2 rounded bg-amber-950/50 border border-amber-500/30 text-amber-200">
                                LLM Error: {msg.retrieval.llm_error}
                              </div>
                            )}
                            <div className="overflow-x-auto">
                              <table className="w-full text-left border-collapse">
                                <thead>
                                  <tr className="text-slate-400 border-b border-slate-800">
                                    <th className="py-1.5 pr-2">Source</th>
                                    <th className="py-1.5 px-2">Loc</th>
                                    <th className="py-1.5 px-2">Semantic</th>
                                    <th className="py-1.5 px-2">BM25</th>
                                    <th className="py-1.5 px-2">Hybrid</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-800/60 font-mono">
                                  {(msg.retrieval.hits || []).map((h) => (
                                    <tr key={h.chunk_id} className="hover:bg-slate-800/30">
                                      <td className="py-1.5 pr-2 font-sans text-sky-300">
                                        <button
                                          onClick={() => setActiveCitation(h)}
                                          className="hover:underline text-left"
                                        >
                                          {h.document_name}
                                        </button>
                                      </td>
                                      <td className="py-1.5 px-2 text-slate-400">{h.page_label}</td>
                                      <td className="py-1.5 px-2 text-emerald-300">{h.semantic_score?.toFixed(3)}</td>
                                      <td className="py-1.5 px-2 text-amber-300">{h.bm25_score?.toFixed(3)}</td>
                                      <td className="py-1.5 px-2 text-white">{h.hybrid_score?.toFixed(3)}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex justify-start">
              <div className="rounded-2xl bg-obsidian-950 border border-slate-800 px-4 py-3 text-xs text-slate-300 flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-sky-400" />
                Retrieving case evidence & verifying citations...
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input box + Voice controls */}
        <div className="p-3 border-t border-slate-800 bg-obsidian-950/80 space-y-2">
          {canWrite && (
            <VoiceInputButton
              language={language}
              onLanguageChange={setLanguage}
              onTranscript={(txt) => setQuestion(txt)}
              disabled={sending}
            />
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="flex items-end gap-2"
          >
            <textarea
              rows={2}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              disabled={!canWrite || sending}
              placeholder={
                canWrite
                  ? 'Ask a question across this case (transcript from voice is editable before sending)...'
                  : 'Read-only Reviewer mode — cannot submit new queries'
              }
              className="flex-1 bg-obsidian-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500 resize-none disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!canWrite || sending || !question.trim()}
              className="h-[46px] px-4 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-medium text-sm flex items-center gap-1.5 transition disabled:opacity-40"
            >
              {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              <span className="hidden sm:inline">Ask</span>
            </button>
          </form>
        </div>
      </div>

      {/* Side Citation Drawer */}
      <CitationDrawer
        caseId={activeCaseId}
        citation={activeCitation}
        onClose={() => setActiveCitation(null)}
      />
    </div>
  );
}
