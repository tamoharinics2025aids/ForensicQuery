import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Scale, Loader2, LogIn } from 'lucide-react';
import { FictionalBanner } from '../components/Layout';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

const DEMO_ACCOUNTS = [
  { label: 'Admin', email: 'admin@forensicquery.sim', pass: 'Admin@123', color: 'border-violet-500/40 text-violet-300 hover:bg-violet-500/10' },
  { label: 'Lead Inv.', email: 'lead@forensicquery.sim', pass: 'Lead@123', color: 'border-sky-500/40 text-sky-300 hover:bg-sky-500/10' },
  { label: 'Investigator', email: 'investigator@forensicquery.sim', pass: 'Inv@123', color: 'border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/10' },
  { label: 'Reviewer', email: 'reviewer@forensicquery.sim', pass: 'Rev@123', color: 'border-amber-500/40 text-amber-300 hover:bg-amber-500/10' },
];

export default function LoginPage() {
  const { login } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [email, setEmail] = useState('lead@forensicquery.sim');
  const [password, setPassword] = useState('Lead@123');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const user = await login(email, password);
      toast(`Welcome back, ${user.full_name}`, 'success');
      navigate('/');
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-obsidian-950 forensic-grid-bg">
      <FictionalBanner />
      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md glass-panel rounded-2xl p-6 sm:p-8 shadow-2xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-11 h-11 rounded-xl bg-sky-500/15 border border-sky-400/40 flex items-center justify-center">
              <Scale className="w-6 h-6 text-sky-400" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white tracking-tight">ForensicQuery</h1>
              <p className="text-xs text-slate-400">Ask Questions Across Evidence · FOR06</p>
            </div>
          </div>

          <h2 className="text-base font-semibold text-slate-100 mb-1">Sign in to workspace</h2>
          <p className="text-xs text-slate-400 mb-5">
            Evidence-grounded RAG assistant with verified citations & strict abstention.
          </p>

          {error && (
            <div className="mb-4 p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-xs text-rose-200">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500"
                placeholder="lead@forensicquery.sim"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-3 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white font-medium text-sm transition disabled:opacity-50"
            >
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <LogIn className="w-4 h-4" />}
              Sign In
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-slate-800">
            <div className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold mb-2">
              Quick-Fill Fictional Demo Accounts
            </div>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                    setError('');
                  }}
                  className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium transition ${acc.color}`}
                >
                  {acc.label}
                </button>
              ))}
            </div>
          </div>

          <p className="mt-5 text-center text-xs text-slate-400">
            Need an account?{' '}
            <Link to="/register" className="text-sky-400 hover:text-sky-300 font-medium">
              Create account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
