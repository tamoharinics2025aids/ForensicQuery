import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  FileText,
  MessageSquare,
  FileBarChart2,
  Users,
  ArrowLeft,
  Loader2,
  UserPlus,
  Trash2,
} from 'lucide-react';
import { apiRequest, downloadAuthenticatedFile } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';
import { CaseStatusBadge, DocStatusBadge, RoleBadge } from '../components/StatusBadge';

export default function CaseDetailPage() {
  const { caseId } = useParams();
  const { user, isAdminOrLead } = useAuth();
  const { setActiveCaseId } = useCases();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [tab, setTab] = useState('documents');
  const [caseInfo, setCaseInfo] = useState(null);
  const [docs, setDocs] = useState([]);
  const [convs, setConvs] = useState([]);
  const [reports, setReports] = useState([]);
  const [members, setMembers] = useState([]);
  const [allUsers, setAllUsers] = useState([]);
  const [assignUserId, setAssignUserId] = useState('');
  const [assignRole, setAssignRole] = useState('investigator');
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      setActiveCaseId(caseId);
      const [c, d, cv, r, m] = await Promise.all([
        apiRequest(`/api/cases/${caseId}`),
        apiRequest(`/api/cases/${caseId}/documents`),
        apiRequest(`/api/cases/${caseId}/conversations`),
        apiRequest(`/api/cases/${caseId}/reports`),
        apiRequest(`/api/cases/${caseId}/members`),
      ]);
      setCaseInfo(c);
      setDocs(d);
      setConvs(cv);
      setReports(r);
      setMembers(m);
      if (isAdminOrLead) {
        apiRequest('/api/auth/users').then(setAllUsers).catch(() => {});
      }
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [caseId, isAdminOrLead, setActiveCaseId, toast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const canManage =
    caseInfo && (user?.role === 'admin' || (user?.role === 'lead' && caseInfo.owner_id === user?.id));

  const handleAssign = async (e) => {
    e.preventDefault();
    if (!assignUserId) return;
    try {
      await apiRequest(`/api/cases/${caseId}/members`, {
        method: 'POST',
        body: { user_id: assignUserId, assigned_role: assignRole },
      });
      toast('Team member assigned.', 'success');
      setAssignUserId('');
      loadAll();
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  const handleRemoveMember = async (uid) => {
    try {
      await apiRequest(`/api/cases/${caseId}/members/${uid}`, { method: 'DELETE' });
      toast('Member removed.', 'success');
      loadAll();
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20 text-slate-400 gap-2">
        <Loader2 className="w-5 h-5 animate-spin" /> Loading case details...
      </div>
    );
  }

  if (!caseInfo) {
    return (
      <div className="glass-panel rounded-xl p-8 text-center text-slate-300">
        Case not found or access denied.
      </div>
    );
  }

  const tabs = [
    { id: 'documents', label: `Documents (${docs.length})`, icon: FileText },
    { id: 'conversations', label: `Conversations (${convs.length})`, icon: MessageSquare },
    { id: 'reports', label: `Reports (${reports.length})`, icon: FileBarChart2 },
    { id: 'members', label: `Members (${members.length})`, icon: Users },
  ];

  return (
    <div className="space-y-6">
      <div>
        <Link to="/cases" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-sky-300 mb-3">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Cases
        </Link>
        <div className="glass-panel rounded-xl p-5 flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <div className="flex flex-wrap items-center gap-2 mb-1.5">
              {caseInfo.case_number && (
                <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-800 text-sky-300 border border-slate-700">
                  {caseInfo.case_number}
                </span>
              )}
              <CaseStatusBadge status={caseInfo.status} />
            </div>
            <h1 className="text-xl font-bold text-white">{caseInfo.title}</h1>
            <p className="text-sm text-slate-400 mt-1 leading-relaxed">{caseInfo.description}</p>
            <p className="text-xs text-slate-500 mt-2">
              Owner: {caseInfo.owner_name || 'N/A'} · Created:{' '}
              {new Date(caseInfo.created_at).toLocaleString()}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => navigate('/documents')}
              className="px-3.5 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-medium text-white"
            >
              Upload Evidence
            </button>
            <button
              onClick={() => navigate('/chat')}
              className="px-3.5 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
            >
              Open AI Chat
            </button>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-medium transition ${
              tab === id
                ? 'bg-sky-500/15 text-sky-300 border border-sky-500/35'
                : 'text-slate-400 hover:text-white hover:bg-slate-800/50 border border-transparent'
            }`}
          >
            <Icon className="w-4 h-4" />
            {label}
          </button>
        ))}
      </div>

      {tab === 'documents' && (
        <div className="glass-panel rounded-xl overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 bg-obsidian-950/60 text-slate-400 uppercase text-[11px]">
                <th className="py-3 px-4">File</th>
                <th className="py-3 px-3">Category</th>
                <th className="py-3 px-3">Pages / Chunks</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-4">SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {docs.length === 0 ? (
                <tr><td colSpan={5} className="py-8 text-center text-slate-400">No documents uploaded.</td></tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id}>
                    <td className="py-3 px-4 font-medium text-slate-100">{d.original_name}</td>
                    <td className="py-3 px-3 capitalize text-slate-400">{d.category}</td>
                    <td className="py-3 px-3 font-mono text-slate-300">{d.page_count}p / {d.chunk_count}c</td>
                    <td className="py-3 px-3"><DocStatusBadge status={d.status} /></td>
                    <td className="py-3 px-4 font-mono text-[10px] text-slate-400">{d.sha256.slice(0, 24)}...</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'conversations' && (
        <div className="glass-panel rounded-xl divide-y divide-slate-800/70">
          {convs.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400">No conversations yet.</div>
          ) : (
            convs.map((cv) => (
              <div key={cv.id} className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium text-white">{cv.title}</div>
                  <div className="text-xs text-slate-400">
                    {cv.message_count} messages · Updated {new Date(cv.updated_at).toLocaleString()}
                  </div>
                </div>
                <button
                  onClick={() => navigate('/chat')}
                  className="px-3 py-1.5 rounded-lg bg-sky-600/20 border border-sky-500/40 text-xs text-sky-300"
                >
                  Open Chat
                </button>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'reports' && (
        <div className="glass-panel rounded-xl divide-y divide-slate-800/70">
          {reports.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400">
              No reports generated yet. Visit the Reports page to generate PDF & DOCX exports.
            </div>
          ) : (
            reports.map((rep) => (
              <div key={rep.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-medium text-white">{rep.title}</div>
                  <div className="text-xs text-slate-400">
                    Generated {new Date(rep.created_at).toLocaleString()} · Mode: {rep.generation_mode}
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() =>
                      downloadAuthenticatedFile(
                        `/api/cases/${caseId}/reports/${rep.id}/download/pdf`,
                        `${rep.title}.pdf`
                      ).catch((e) => toast(e.message, 'error'))
                    }
                    className="px-3 py-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 text-sky-300 text-xs"
                  >
                    PDF
                  </button>
                  <button
                    onClick={() =>
                      downloadAuthenticatedFile(
                        `/api/cases/${caseId}/reports/${rep.id}/download/docx`,
                        `${rep.title}.docx`
                      ).catch((e) => toast(e.message, 'error'))
                    }
                    className="px-3 py-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 text-xs"
                  >
                    DOCX
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'members' && (
        <div className="space-y-4">
          {canManage && (
            <form onSubmit={handleAssign} className="glass-panel rounded-xl p-4 flex flex-wrap items-end gap-3">
              <div className="flex-1 min-w-[200px]">
                <label className="block text-[11px] uppercase text-slate-400 mb-1">Assign User</label>
                <select
                  required
                  value={assignUserId}
                  onChange={(e) => setAssignUserId(e.target.value)}
                  className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
                >
                  <option value="">Select user...</option>
                  {allUsers.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} ({u.email} — {u.role})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] uppercase text-slate-400 mb-1">Case Role</label>
                <select
                  value={assignRole}
                  onChange={(e) => setAssignRole(e.target.value)}
                  className="bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
                >
                  <option value="investigator">Investigator</option>
                  <option value="reviewer">Reviewer (Read-only)</option>
                  <option value="lead">Lead Investigator</option>
                </select>
              </div>
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
              >
                <UserPlus className="w-3.5 h-3.5" /> Assign
              </button>
            </form>
          )}

          <div className="glass-panel rounded-xl divide-y divide-slate-800/70">
            {members.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">No additional members assigned.</div>
            ) : (
              members.map((m) => (
                <div key={m.id} className="p-4 flex items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-white">{m.full_name}</div>
                    <div className="text-xs text-slate-400">{m.email}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <RoleBadge role={m.assigned_role} />
                    {canManage && (
                      <button
                        onClick={() => handleRemoveMember(m.user_id)}
                        className="text-slate-400 hover:text-rose-400 p-1"
                        title="Remove member"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
