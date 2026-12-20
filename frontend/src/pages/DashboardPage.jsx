import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FolderKanban,
  FileText,
  Layers,
  MessageSquareText,
  Plus,
  UploadCloud,
  Sparkles,
  Loader2,
  Activity,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  AreaChart,
  Area,
} from 'recharts';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';
import { CaseStatusBadge } from '../components/StatusBadge';

export default function DashboardPage() {
  const { user, canWrite } = useAuth();
  const { setActiveCaseId } = useCases();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest('/api/dashboard')
      .then(setData)
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  }, [toast]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24 text-slate-400 gap-2">
        <Loader2 className="w-5 h-5 animate-spin" /> Loading dashboard...
      </div>
    );
  }

  const totals = data?.totals || { cases: 0, documents: 0, chunks: 0, queries: 0, reports: 0 };

  const cards = [
    { label: 'Active Cases', value: totals.cases, icon: FolderKanban, color: 'text-sky-400 bg-sky-500/10 border-sky-500/30' },
    { label: 'Evidence Documents', value: totals.documents, icon: FileText, color: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30' },
    { label: 'Indexed Chunks', value: totals.chunks, icon: Layers, color: 'text-violet-400 bg-violet-500/10 border-violet-500/30' },
    { label: 'AI Queries Logged', value: totals.queries, icon: MessageSquareText, color: 'text-amber-400 bg-amber-500/10 border-amber-500/30' },
  ];

  return (
    <div className="space-y-6">
      {/* Header & Quick actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            Welcome, {user?.full_name?.split(' ')[0]}
          </h1>
          <p className="text-sm text-slate-400 mt-0.5">
            ForensicQuery command overview · grounded Q&A across fictional case files.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canWrite && (
            <>
              <Link
                to="/cases"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 bg-obsidian-900 hover:bg-slate-800 text-xs font-medium text-white"
              >
                <Plus className="w-3.5 h-3.5" /> Create Case
              </Link>
              <Link
                to="/documents"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 bg-obsidian-900 hover:bg-slate-800 text-xs font-medium text-white"
              >
                <UploadCloud className="w-3.5 h-3.5" /> Upload Evidence
              </Link>
            </>
          )}
          <Link
            to="/chat"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
          >
            <Sparkles className="w-3.5 h-3.5" /> Start Investigation
          </Link>
        </div>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="glass-panel rounded-xl p-5 flex items-center justify-between">
            <div>
              <div className="text-xs text-slate-400 font-medium">{label}</div>
              <div className="text-3xl font-bold text-white mt-1 font-mono">{value}</div>
            </div>
            <div className={`w-11 h-11 rounded-xl border flex items-center justify-center ${color}`}>
              <Icon className="w-5 h-5" />
            </div>
          </div>
        ))}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white mb-4">Queries per Day (Last 7 Days)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.charts?.queries_per_day || []}>
                <defs>
                  <linearGradient id="qGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="date" stroke="#64748b" fontSize={11} />
                <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} />
                <Tooltip
                  contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8, fontSize: 12 }}
                />
                <Area type="monotone" dataKey="queries" stroke="#38bdf8" fillOpacity={1} fill="url(#qGrad)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-panel rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white mb-4">Documents by File Type</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.charts?.documents_by_type || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="type" stroke="#64748b" fontSize={11} />
                <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} />
                <Tooltip
                  contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8, fontSize: 12 }}
                />
                <Bar dataKey="count" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent cases & recent activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-xl p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-white">Recent Investigations</h2>
            <Link to="/cases" className="text-xs text-sky-400 hover:underline">View all</Link>
          </div>
          <div className="divide-y divide-slate-800/80">
            {(data?.recent_cases || []).length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">No cases accessible yet.</p>
            ) : (
              data.recent_cases.map((c) => (
                <div
                  key={c.id}
                  onClick={() => {
                    setActiveCaseId(c.id);
                    navigate(`/cases/${c.id}`);
                  }}
                  className="py-3 flex items-center justify-between gap-3 cursor-pointer hover:bg-slate-800/30 px-2 rounded-lg transition"
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-100 truncate">{c.title}</div>
                    <div className="text-[11px] text-slate-400">
                      {c.case_number || 'No Ref'} · {c.document_count} documents
                    </div>
                  </div>
                  <CaseStatusBadge status={c.status} />
                </div>
              ))
            )}
          </div>
        </div>

        <div className="glass-panel rounded-xl p-5">
          <div className="flex items-center gap-2 mb-3">
            <Activity className="w-4 h-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-white">Recent Activity</h2>
          </div>
          <div className="divide-y divide-slate-800/80 max-h-72 overflow-y-auto">
            {(data?.recent_activity || []).length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">No recent events logged.</p>
            ) : (
              data.recent_activity.map((a) => (
                <div key={a.id} className="py-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-sky-300">
                      {a.action}
                    </span>
                    <span className="text-[10px] text-slate-500">
                      {new Date(a.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-slate-300 mt-1 leading-snug">{a.details}</p>
                  <span className="text-[10px] text-slate-500">{a.user_email}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
