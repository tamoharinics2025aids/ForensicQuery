import React, { useCallback, useEffect, useState } from 'react';
import { FileBarChart2, Download, Loader2, Trash2, Plus } from 'lucide-react';
import { apiRequest, downloadAuthenticatedFile } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';

export default function ReportsPage() {
  const { canWrite } = useAuth();
  const { activeCase, activeCaseId, refreshCases } = useCases();
  const { toast, confirm } = useToast();

  const [reports, setReports] = useState([]);
  const [title, setTitle] = useState('');
  const [generating, setGenerating] = useState(false);
  const [loading, setLoading] = useState(false);

  const loadReports = useCallback(async () => {
    if (!activeCaseId) return;
    setLoading(true);
    try {
      const list = await apiRequest(`/api/cases/${activeCaseId}/reports`);
      setReports(list);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [activeCaseId, toast]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!activeCaseId || generating) return;
    setGenerating(true);
    try {
      const qs = title.trim() ? `?title=${encodeURIComponent(title.trim())}` : '';
      const created = await apiRequest(`/api/cases/${activeCaseId}/reports/generate${qs}`, {
        method: 'POST',
      });
      setTitle('');
      setReports((prev) => [created, ...prev]);
      refreshCases();
      toast('Generated PDF & DOCX investigation reports.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDelete = async (rep) => {
    const ok = await confirm({
      title: 'Delete Report?',
      message: `Remove generated report "${rep.title}"?`,
      confirmLabel: 'Delete',
      danger: true,
    });
    if (!ok) return;
    try {
      await apiRequest(`/api/cases/${activeCaseId}/reports/${rep.id}`, { method: 'DELETE' });
      setReports((prev) => prev.filter((r) => r.id !== rep.id));
      toast('Report deleted.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  if (!activeCaseId) {
    return (
      <div className="glass-panel rounded-xl p-10 text-center text-slate-300">
        Select a case to generate PDF & DOCX investigation reports.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Investigation Reports</h1>
        <p className="text-sm text-slate-400 mt-0.5">
          Generates PDF & DOCX reports strictly from evidence in{' '}
          <span className="text-sky-300">{activeCase?.title}</span> — separating verified document facts from AI interpretations, with SHA-256 hash manifest.
        </p>
      </div>

      {canWrite && (
        <form onSubmit={handleGenerate} className="glass-panel rounded-xl p-5 flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[240px]">
            <label className="block text-xs font-medium text-slate-300 mb-1">Report Title (optional)</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={`${activeCase?.case_number || 'Case'} Investigation Summary`}
              className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-sky-500"
            />
          </div>
          <button
            type="submit"
            disabled={generating}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition disabled:opacity-50"
          >
            {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
            Generate PDF & DOCX
          </button>
        </form>
      )}

      <div className="glass-panel rounded-xl overflow-hidden">
        {loading ? (
          <div className="py-12 text-center text-slate-400 text-sm">
            <Loader2 className="w-4 h-4 animate-spin inline mr-2" /> Loading reports...
          </div>
        ) : reports.length === 0 ? (
          <div className="py-12 text-center text-slate-400 text-sm">
            <FileBarChart2 className="w-9 h-9 mx-auto mb-2 text-slate-600" />
            No reports generated for this case yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-800/70">
            {reports.map((rep) => (
              <div key={rep.id} className="p-4 flex flex-wrap items-center justify-between gap-4 hover:bg-slate-800/30">
                <div>
                  <h3 className="text-sm font-semibold text-white">{rep.title}</h3>
                  <div className="text-xs text-slate-400 mt-0.5">
                    {new Date(rep.created_at).toLocaleString()} · Mode:{' '}
                    <span className="font-mono text-slate-300">{rep.generation_mode}</span> ·{' '}
                    {rep.stats?.document_count || 0} docs · {rep.stats?.contradiction_count || 0} contradictions
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {rep.has_pdf && (
                    <button
                      onClick={() =>
                        downloadAuthenticatedFile(
                          `/api/cases/${activeCaseId}/reports/${rep.id}/download/pdf`,
                          `${rep.title.replace(/\s+/g, '_')}.pdf`
                        ).catch((e) => toast(e.message, 'error'))
                      }
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-sky-300 text-xs font-medium"
                    >
                      <Download className="w-3.5 h-3.5" /> PDF
                    </button>
                  )}
                  {rep.has_docx && (
                    <button
                      onClick={() =>
                        downloadAuthenticatedFile(
                          `/api/cases/${activeCaseId}/reports/${rep.id}/download/docx`,
                          `${rep.title.replace(/\s+/g, '_')}.docx`
                        ).catch((e) => toast(e.message, 'error'))
                      }
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 text-xs font-medium"
                    >
                      <Download className="w-3.5 h-3.5" /> DOCX
                    </button>
                  )}
                  {canWrite && (
                    <button
                      onClick={() => handleDelete(rep)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10"
                      title="Delete report"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
