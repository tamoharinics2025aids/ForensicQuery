import React, { useCallback, useEffect, useState } from 'react';
import { ClipboardList, Loader2, RefreshCw } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export default function AuditLogPage() {
  const { isAdminOrLead } = useAuth();
  const { toast } = useToast();
  const [data, setData] = useState({ total: 0, available_actions: [], logs: [] });
  const [actionFilter, setActionFilter] = useState('all');
  const [userFilter, setUserFilter] = useState('');
  const [loading, setLoading] = useState(false);

  const loadLogs = useCallback(async () => {
    if (!isAdminOrLead) return;
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (actionFilter !== 'all') params.set('action', actionFilter);
      if (userFilter.trim()) params.set('user_email', userFilter.trim());
      const res = await apiRequest(`/api/audit?${params.toString()}`);
      setData(res);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [isAdminOrLead, actionFilter, userFilter, toast]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  if (!isAdminOrLead) {
    return (
      <div className="glass-panel rounded-xl p-10 text-center text-amber-300 text-sm">
        Audit Log access is restricted to Admin and Lead Investigator roles.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Audit Log</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Tracks logins, uploads, integrity checks, queries, reports, deletions, and role changes.
          </p>
        </div>
        <button
          onClick={loadLogs}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 bg-obsidian-900 hover:bg-slate-800 text-xs font-medium text-white"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <div className="glass-panel rounded-xl p-4 flex flex-wrap items-center gap-3">
        <select
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
        >
          <option value="all">All actions</option>
          {data.available_actions.map((a) => (
            <option key={a} value={a}>{a}</option>
          ))}
        </select>
        <input
          value={userFilter}
          onChange={(e) => setUserFilter(e.target.value)}
          placeholder="Filter by user email..."
          className="bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white flex-1 min-w-[200px]"
        />
        <span className="text-xs text-slate-400 font-mono">{data.total} entries</span>
      </div>

      <div className="glass-panel rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 bg-obsidian-950/60 text-[11px] uppercase text-slate-400">
                <th className="py-3 px-4">Timestamp</th>
                <th className="py-3 px-3">User</th>
                <th className="py-3 px-3">Action</th>
                <th className="py-3 px-4">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {loading ? (
                <tr>
                  <td colSpan={4} className="py-12 text-center text-slate-400">
                    <Loader2 className="w-4 h-4 animate-spin inline mr-2" /> Loading audit trail...
                  </td>
                </tr>
              ) : data.logs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-12 text-center text-slate-400">
                    <ClipboardList className="w-8 h-8 mx-auto mb-2 text-slate-600" />
                    No audit entries match filters.
                  </td>
                </tr>
              ) : (
                data.logs.map((entry) => (
                  <tr key={entry.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 px-4 font-mono text-[11px] text-slate-400 whitespace-nowrap">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3 text-slate-300 whitespace-nowrap">{entry.user_email}</td>
                    <td className="py-2.5 px-3">
                      <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-slate-800 text-sky-300 border border-slate-700">
                        {entry.action}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-slate-200">{entry.details}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
