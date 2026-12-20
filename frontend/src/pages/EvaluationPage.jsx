import React, { useCallback, useEffect, useState } from 'react';
import { Play, CheckCircle2, XCircle, Loader2, FlaskConical, Clock } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';

function pct(val) {
  if (typeof val !== 'number') return '—';
  return `${Math.round(val * 100)}%`;
}

export default function EvaluationPage() {
  const { canWrite } = useAuth();
  const { activeCase, activeCaseId } = useCases();
  const { toast } = useToast();

  const [questions, setQuestions] = useState([]);
  const [runs, setRuns] = useState([]);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(false);

  const loadData = useCallback(async () => {
    if (!activeCaseId) return;
    setLoading(true);
    try {
      const [qs, rs] = await Promise.all([
        apiRequest(`/api/cases/${activeCaseId}/evaluation/questions`),
        apiRequest(`/api/cases/${activeCaseId}/evaluation/runs`),
      ]);
      setQuestions(qs);
      setRuns(rs);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [activeCaseId, toast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunEval = async () => {
    if (!activeCaseId || running) return;
    setRunning(true);
    try {
      const run = await apiRequest(`/api/cases/${activeCaseId}/evaluation/run`, {
        method: 'POST',
      });
      setRuns((prev) => [run, ...prev]);
      toast(
        `Evaluation finished: ${run.metrics.total_passed}/${run.metrics.total_questions} passed (${pct(run.metrics.overall_accuracy)})`,
        'success'
      );
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setRunning(false);
    }
  };

  if (!activeCaseId) {
    return (
      <div className="glass-panel rounded-xl p-10 text-center text-slate-300">
        Select Case UT-2026-014 to run the 20-question RAG evaluation benchmark.
      </div>
    );
  }

  const latest = runs[0] || null;
  const m = latest?.metrics || null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">RAG Evaluation Benchmark</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Runs {questions.length} built-in questions (answerable, contradiction, unanswerable) through the live pipeline for{' '}
            <span className="text-sky-300">{activeCase?.title}</span>.
          </p>
        </div>
        {canWrite && (
          <button
            onClick={handleRunEval}
            disabled={running}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition disabled:opacity-50"
          >
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {running ? 'Running 20 Questions...' : 'Run Evaluation'}
          </button>
        )}
      </div>

      {/* Metrics KPI strip */}
      {m && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {[
            { label: 'Answer Accuracy', val: pct(m.answer_accuracy), sub: `${m.answerable_count} answerable/contra`, color: 'text-emerald-300' },
            { label: 'Citation Correctness', val: pct(m.citation_correctness), sub: 'Expected source cited', color: 'text-sky-300' },
            { label: 'Abstention Rate', val: pct(m.abstention_rate), sub: `${m.unanswerable_count} out-of-evidence`, color: 'text-violet-300' },
            { label: 'False Abstention', val: pct(m.false_abstention_rate), sub: 'Lower is better', color: 'text-amber-300' },
            { label: 'Avg Latency', val: `${Math.round(m.avg_latency_ms)} ms`, sub: `${m.total_passed}/${m.total_questions} passed`, color: 'text-white' },
          ].map((k) => (
            <div key={k.label} className="glass-panel rounded-xl p-4">
              <div className="text-[11px] text-slate-400 font-medium">{k.label}</div>
              <div className={`text-2xl font-bold font-mono mt-1 ${k.color}`}>{k.val}</div>
              <div className="text-[10px] text-slate-500 mt-0.5">{k.sub}</div>
            </div>
          ))}
        </div>
      )}

      {loading ? (
        <div className="py-16 text-center text-slate-400 text-sm flex items-center justify-center gap-2">
          <Loader2 className="w-4 h-4 animate-spin" /> Loading evaluation suite...
        </div>
      ) : latest ? (
        <div className="glass-panel rounded-xl overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-800 bg-obsidian-950/60 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-white">
              Latest Run Results ({new Date(latest.created_at).toLocaleString()})
            </span>
            <span className="font-mono text-emerald-300">
              Overall: {m.total_passed}/{m.total_questions} ({pct(m.overall_accuracy)})
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400 bg-obsidian-950/40">
                  <th className="py-3 px-3">ID</th>
                  <th className="py-3 px-3">Category</th>
                  <th className="py-3 px-3">Question</th>
                  <th className="py-3 px-3">Expected</th>
                  <th className="py-3 px-3">Best Sim</th>
                  <th className="py-3 px-3">Retrieved / Cited Sources</th>
                  <th className="py-3 px-3">Latency</th>
                  <th className="py-3 px-3 text-right">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {latest.results.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-800/30">
                    <td className="py-3 px-3 font-mono text-slate-400">{r.id}</td>
                    <td className="py-3 px-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                          r.category === 'contradiction'
                            ? 'bg-amber-500/15 text-amber-300 border-amber-500/35'
                            : r.category === 'unanswerable'
                            ? 'bg-rose-500/15 text-rose-300 border-rose-500/35'
                            : 'bg-sky-500/15 text-sky-300 border-sky-500/35'
                        }`}
                      >
                        {r.category}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-slate-200 max-w-xs">{r.question}</td>
                    <td className="py-3 px-3 text-[11px] text-slate-400">
                      {r.expected_abstain ? 'Abstain' : r.expected_docs.join(', ')}
                    </td>
                    <td className="py-3 px-3 font-mono text-slate-300">
                      {typeof r.best_semantic_score === 'number' ? r.best_semantic_score.toFixed(3) : '—'}
                    </td>
                    <td className="py-3 px-3 text-[11px] text-slate-300 max-w-[220px]">
                      {r.actual_abstained ? (
                        <span className="text-rose-300 italic">Abstained</span>
                      ) : (
                        (r.cited_docs?.length ? r.cited_docs : r.retrieved_docs).join(', ')
                      )}
                    </td>
                    <td className="py-3 px-3 font-mono text-slate-400 whitespace-nowrap">
                      <Clock className="w-3 h-3 inline mr-1 opacity-70" />
                      {Math.round(r.latency_ms)}ms
                    </td>
                    <td className="py-3 px-3 text-right whitespace-nowrap">
                      {r.passed ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400 font-semibold">
                          <CheckCircle2 className="w-4 h-4" /> PASS
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-400 font-semibold">
                          <XCircle className="w-4 h-4" /> FAIL
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="glass-panel rounded-xl p-10 text-center">
          <FlaskConical className="w-10 h-10 text-slate-500 mx-auto mb-3" />
          <h3 className="text-base font-semibold text-white">No evaluation runs yet</h3>
          <p className="text-xs text-slate-400 mt-1">
            Click <strong>Run Evaluation</strong> above to execute all {questions.length} benchmark questions through the live RAG pipeline.
          </p>
        </div>
      )}
    </div>
  );
}
