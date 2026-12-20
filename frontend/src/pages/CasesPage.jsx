import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Plus,
  Database,
  FolderOpen,
  FileText,
  MessageSquare,
  Trash2,
  Edit3,
  Loader2,
  Layers,
  X,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';
import { CaseStatusBadge } from '../components/StatusBadge';

export default function CasesPage() {
  const { user, canWrite } = useAuth();
  const { cases, activeCaseId, setActiveCaseId, refreshCases, loadingCases } = useCases();
  const { toast, confirm } = useToast();
  const navigate = useNavigate();

  const [modalOpen, setModalOpen] = useState(false);
  const [editingCase, setEditingCase] = useState(null);
  const [form, setForm] = useState({ title: '', case_number: '', description: '', status: 'open' });
  const [saving, setSaving] = useState(false);
  const [seeding, setSeeding] = useState(false);

  const openCreate = () => {
    setEditingCase(null);
    setForm({ title: '', case_number: '', description: '', status: 'open' });
    setModalOpen(true);
  };

  const openEdit = (c) => {
    setEditingCase(c);
    setForm({
      title: c.title,
      case_number: c.case_number || '',
      description: c.description || '',
      status: c.status,
    });
    setModalOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editingCase) {
        await apiRequest(`/api/cases/${editingCase.id}`, { method: 'PATCH', body: form });
        toast('Case updated.', 'success');
      } else {
        const created = await apiRequest('/api/cases', { method: 'POST', body: form });
        setActiveCaseId(created.id);
        toast(`Case "${created.title}" created.`, 'success');
      }
      setModalOpen(false);
      await refreshCases();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (c) => {
    const ok = await confirm({
      title: 'Delete Case?',
      message: `Permanently delete "${c.title}" along with all uploaded documents, vector chunks, conversations, and reports?`,
      confirmLabel: 'Delete Case',
      danger: true,
    });
    if (!ok) return;
    try {
      await apiRequest(`/api/cases/${c.id}`, { method: 'DELETE' });
      toast('Case deleted.', 'success');
      await refreshCases();
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  const handleLoadDemo = async () => {
    setSeeding(true);
    try {
      const res = await apiRequest('/api/cases/load-demo', { method: 'POST' });
      await refreshCases();
      if (res.primary_case_id) setActiveCaseId(res.primary_case_id);
      toast('Loaded demo cases UT-2026-014 and OA-2026-003 with real generated evidence files.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setSeeding(false);
    }
  };

  const canManageCase = (c) =>
    user?.role === 'admin' || (user?.role === 'lead' && c.owner_id === user?.id);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Investigation Cases</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Every document, chunk, conversation, and report is strictly isolated by case ID.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canWrite && (
            <button
              onClick={handleLoadDemo}
              disabled={seeding}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-200 text-sm font-medium transition disabled:opacity-50"
            >
              {seeding ? <Loader2 className="w-4 h-4 animate-spin" /> : <Database className="w-4 h-4" />}
              Load Demo Case
            </button>
          )}
          {canWrite && (
            <button
              onClick={openCreate}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition"
            >
              <Plus className="w-4 h-4" />
              New Case
            </button>
          )}
        </div>
      </div>

      {loadingCases ? (
        <div className="flex items-center justify-center py-20 text-slate-400 gap-2">
          <Loader2 className="w-5 h-5 animate-spin" /> Loading cases...
        </div>
      ) : cases.length === 0 ? (
        <div className="glass-panel rounded-xl p-10 text-center">
          <FolderOpen className="w-10 h-10 text-slate-500 mx-auto mb-3" />
          <h3 className="text-base font-semibold text-white">No cases yet</h3>
          <p className="text-sm text-slate-400 mt-1 mb-5">
            Create your first case or load the fictional University Laptop Theft simulation.
          </p>
          {canWrite && (
            <button
              onClick={handleLoadDemo}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-sm font-medium"
            >
              <Database className="w-4 h-4" /> Load Demo Case (UT-2026-014)
            </button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {cases.map((c) => {
            const isActive = c.id === activeCaseId;
            return (
              <div
                key={c.id}
                className={`glass-panel rounded-xl p-5 flex flex-col justify-between transition ${
                  isActive ? 'ring-1 ring-sky-500/60 border-sky-500/40' : 'hover:border-slate-600'
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div className="flex flex-wrap items-center gap-2">
                      {c.case_number && (
                        <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-slate-800 text-sky-300 border border-slate-700">
                          {c.case_number}
                        </span>
                      )}
                      {c.is_demo && (
                        <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          Demo
                        </span>
                      )}
                    </div>
                    <CaseStatusBadge status={c.status} />
                  </div>

                  <h3 className="text-base font-semibold text-white leading-snug">{c.title}</h3>
                  <p className="text-xs text-slate-400 mt-1.5 line-clamp-3 leading-relaxed">
                    {c.description || 'No description provided.'}
                  </p>

                  <div className="grid grid-cols-3 gap-2 mt-4 pt-3 border-t border-slate-800/80 text-center">
                    <div>
                      <div className="text-sm font-semibold text-white">{c.document_count}</div>
                      <div className="text-[10px] text-slate-400 uppercase flex items-center justify-center gap-1">
                        <FileText className="w-3 h-3" /> Docs
                      </div>
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-white">{c.chunk_count}</div>
                      <div className="text-[10px] text-slate-400 uppercase flex items-center justify-center gap-1">
                        <Layers className="w-3 h-3" /> Chunks
                      </div>
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-white">{c.conversation_count}</div>
                      <div className="text-[10px] text-slate-400 uppercase flex items-center justify-center gap-1">
                        <MessageSquare className="w-3 h-3" /> Chats
                      </div>
                    </div>
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between gap-2">
                  <div className="flex gap-2">
                    <button
                      onClick={() => {
                        setActiveCaseId(c.id);
                        navigate(`/cases/${c.id}`);
                      }}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-white transition"
                    >
                      Open
                    </button>
                    <button
                      onClick={() => {
                        setActiveCaseId(c.id);
                        navigate('/chat');
                      }}
                      className="px-3 py-1.5 rounded-lg bg-sky-600/20 hover:bg-sky-600/30 border border-sky-500/40 text-xs font-medium text-sky-300 transition"
                    >
                      Investigate
                    </button>
                  </div>
                  {canManageCase(c) && (
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => openEdit(c)}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
                        title="Edit case"
                      >
                        <Edit3 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleDelete(c)}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-rose-300 hover:bg-rose-500/10"
                        title="Delete case"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Create/Edit modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="w-full max-w-lg rounded-xl border border-slate-700 bg-obsidian-850 p-6 shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-white">
                {editingCase ? 'Edit Case' : 'Create New Case'}
              </h2>
              <button onClick={() => setModalOpen(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSave} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Case Title *</label>
                <input
                  required
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="e.g. Lab Inventory Discrepancy"
                  className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-sky-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Case Number</label>
                  <input
                    value={form.case_number}
                    onChange={(e) => setForm({ ...form, case_number: e.target.value })}
                    placeholder="CASE-2026-099"
                    className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm font-mono text-white focus:outline-none focus:border-sky-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Status</label>
                  <select
                    value={form.status}
                    onChange={(e) => setForm({ ...form, status: e.target.value })}
                    className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-sky-500"
                  >
                    <option value="open">Open</option>
                    <option value="in_review">In Review</option>
                    <option value="closed">Closed</option>
                    <option value="archived">Archived</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Description</label>
                <textarea
                  rows={3}
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder="Brief summary of the fictional investigation..."
                  className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-sky-500"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 text-sm rounded-lg border border-slate-700 text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg bg-sky-600 hover:bg-sky-500 text-white disabled:opacity-50"
                >
                  {saving && <Loader2 className="w-4 h-4 animate-spin" />}
                  {editingCase ? 'Save Changes' : 'Create Case'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
