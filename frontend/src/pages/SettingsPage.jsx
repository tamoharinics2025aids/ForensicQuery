import React, { useEffect, useState } from 'react';
import { Save, Loader2, ShieldCheck, AlertTriangle, Database, ScanText, Users } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { RoleBadge } from '../components/StatusBadge';

export default function SettingsPage() {
  const { isAdmin, isAdminOrLead, setUser } = useAuth();
  const { toast } = useToast();

  const [settingsData, setSettingsData] = useState(null);
  const [fullName, setFullName] = useState('');
  const [language, setLanguage] = useState('en-US');
  const [minSim, setMinSim] = useState(0.32);
  const [topK, setTopK] = useState(8);
  const [bm25Weight, setBm25Weight] = useState(0.35);
  const [users, setUsers] = useState([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiRequest('/api/settings')
      .then((d) => {
        setSettingsData(d);
        setFullName(d.profile.full_name);
        setLanguage(d.profile.preferred_language);
        setMinSim(d.rag.min_similarity);
        setTopK(d.rag.top_k);
        setBm25Weight(d.rag.bm25_weight);
      })
      .catch((err) => toast(err.message, 'error'));

    if (isAdmin) {
      apiRequest('/api/auth/users').then(setUsers).catch(() => {});
    }
  }, [isAdmin, toast]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await apiRequest('/api/settings', {
        method: 'PATCH',
        body: {
          full_name: fullName,
          preferred_language: language,
          ...(isAdminOrLead
            ? {
                min_similarity: Number(minSim),
                rag_top_k: Number(topK),
                hybrid_bm25_weight: Number(bm25Weight),
              }
            : {}),
        },
      });
      setSettingsData(updated);
      setUser((prev) => ({
        ...prev,
        full_name: updated.profile.full_name,
        preferred_language: updated.profile.preferred_language,
      }));
      toast('Settings saved.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleRoleChange = async (userId, newRole) => {
    try {
      const u = await apiRequest(`/api/auth/users/${userId}/role`, {
        method: 'PATCH',
        body: { role: newRole },
      });
      setUsers((prev) => prev.map((it) => (it.id === userId ? u : it)));
      toast(`Updated ${u.email} to ${newRole}.`, 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  if (!settingsData) {
    return (
      <div className="py-16 text-center text-slate-400">
        <Loader2 className="w-5 h-5 animate-spin inline mr-2" /> Loading settings...
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Settings & System Status</h1>
        <p className="text-sm text-slate-400 mt-0.5">
          Manage your profile, voice language, RAG thresholds, and inspect live backend health.
        </p>
      </div>

      {/* Live system health cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="glass-panel rounded-xl p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>LLM Provider</span>
            {settingsData.llm.configured ? (
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-amber-400" />
            )}
          </div>
          <div className="text-sm font-semibold text-white">
            {settingsData.llm.configured
              ? `${settingsData.llm.provider} · ${settingsData.llm.model}`
              : 'RETRIEVAL-ONLY MODE'}
          </div>
          <p className="text-[11px] text-slate-400 leading-snug">{settingsData.llm.message}</p>
        </div>

        <div className="glass-panel rounded-xl p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Vector DB (Chroma)</span>
            <Database className="w-4 h-4 text-sky-400" />
          </div>
          <div className="text-sm font-semibold text-white capitalize">
            {settingsData.vector_db.status} · {settingsData.vector_db.total_chunks ?? 0} chunks
          </div>
          <p className="text-[11px] text-slate-400 font-mono truncate">
            {settingsData.vector_db.embedder_backend}
          </p>
        </div>

        <div className="glass-panel rounded-xl p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>OCR Engine</span>
            <ScanText className={`w-4 h-4 ${settingsData.ocr.available ? 'text-emerald-400' : 'text-amber-400'}`} />
          </div>
          <div className="text-sm font-semibold text-white">
            {settingsData.ocr.available ? 'Available (Tesseract)' : 'Unavailable'}
          </div>
          <p className="text-[11px] text-slate-400 leading-snug">{settingsData.ocr.reason}</p>
        </div>
      </div>

      {/* Preferences form */}
      <form onSubmit={handleSave} className="glass-panel rounded-xl p-6 space-y-5">
        <h2 className="text-base font-semibold text-white">Profile & RAG Thresholds</h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Voice Assistant Language</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              <option value="en-US">English (Primary)</option>
              <option value="ta-IN">Tamil (ta-IN)</option>
              <option value="hi-IN">Hindi (hi-IN)</option>
            </select>
          </div>
        </div>

        <div className="pt-4 border-t border-slate-800 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                MIN_SIMILARITY (Abstention Guard)
              </label>
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                disabled={!isAdminOrLead}
                value={minSim}
                onChange={(e) => setMinSim(e.target.value)}
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm font-mono text-white disabled:opacity-50"
              />
              <span className="text-[10px] text-slate-500">Default: 0.35 (below → abstain)</span>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Top-K Chunks</label>
              <input
                type="number"
                min="1"
                max="20"
                disabled={!isAdminOrLead}
                value={topK}
                onChange={(e) => setTopK(e.target.value)}
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm font-mono text-white disabled:opacity-50"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">BM25 Hybrid Weight</label>
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                disabled={!isAdminOrLead}
                value={bm25Weight}
                onChange={(e) => setBm25Weight(e.target.value)}
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-sm font-mono text-white disabled:opacity-50"
              />
            </div>
          </div>
          {!isAdminOrLead && (
            <p className="text-[11px] text-amber-300">
              Only Admin or Lead Investigator can modify global RAG thresholds.
            </p>
          )}
        </div>

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium disabled:opacity-50"
        >
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
          Save Settings
        </button>
      </form>

      {/* Admin user management */}
      {isAdmin && (
        <div className="glass-panel rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-800 flex items-center gap-2">
            <Users className="w-4 h-4 text-violet-400" />
            <h2 className="text-sm font-semibold text-white">User Role Management (Admin)</h2>
          </div>
          <div className="divide-y divide-slate-800/70">
            {users.map((u) => (
              <div key={u.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-medium text-white">{u.full_name}</div>
                  <div className="text-slate-400">{u.email}</div>
                </div>
                <div className="flex items-center gap-3">
                  <RoleBadge role={u.role} />
                  <select
                    value={u.role}
                    onChange={(e) => handleRoleChange(u.id, e.target.value)}
                    className="bg-obsidian-950 border border-slate-700 rounded px-2 py-1 text-xs text-white"
                  >
                    <option value="admin">admin</option>
                    <option value="lead">lead</option>
                    <option value="investigator">investigator</option>
                    <option value="reviewer">reviewer</option>
                  </select>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
