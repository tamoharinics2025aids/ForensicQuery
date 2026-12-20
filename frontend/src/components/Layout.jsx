import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  FolderKanban,
  FileUp,
  MessageSquareText,
  SearchCheck,
  FlaskConical,
  FileBarChart2,
  ClipboardList,
  Settings,
  LogOut,
  ShieldAlert,
  Menu,
  X,
  Scale,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { RoleBadge } from './StatusBadge';

const FICTIONAL_BANNER = 'FICTIONAL DATA ONLY – SIMULATION. Not real evidence or legal advice.';

export function FictionalBanner() {
  return (
    <div className="w-full bg-amber-500/15 border-b border-amber-500/35 text-amber-200 px-3 py-1.5 text-xs font-medium flex items-center justify-center gap-2 text-center shrink-0">
      <ShieldAlert className="w-3.5 h-3.5 text-amber-400 shrink-0" />
      <span>{FICTIONAL_BANNER}</span>
    </div>
  );
}

export default function Layout({ children }) {
  const { user, logout, isAdminOrLead } = useAuth();
  const { cases, activeCaseId, setActiveCaseId } = useCases();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const navigate = useNavigate();

  const navItems = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/cases', label: 'Cases', icon: FolderKanban },
    { to: '/documents', label: 'Documents', icon: FileUp },
    { to: '/chat', label: 'AI Chat', icon: MessageSquareText },
    { to: '/evidence', label: 'Evidence Explorer', icon: SearchCheck },
    { to: '/evaluation', label: 'Evaluation', icon: FlaskConical },
    { to: '/reports', label: 'Reports', icon: FileBarChart2 },
    ...(isAdminOrLead ? [{ to: '/audit', label: 'Audit Log', icon: ClipboardList }] : []),
    { to: '/settings', label: 'Settings', icon: Settings },
  ];

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-obsidian-900 border-r border-slate-800/80">
      <div className="p-4 flex items-center justify-between border-b border-slate-800/80">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-sky-500/15 border border-sky-400/40 flex items-center justify-center">
            <Scale className="w-5 h-5 text-sky-400" />
          </div>
          <div>
            <div className="text-sm font-bold text-white tracking-tight leading-none">
              ForensicQuery
            </div>
            <div className="text-[10px] text-slate-400 uppercase tracking-widest mt-1">
              Evidence AI · FOR06
            </div>
          </div>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden text-slate-400 hover:text-white"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Active case quick switcher */}
      <div className="p-3 border-b border-slate-800/80">
        <label className="block text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1.5">
          Active Case Context
        </label>
        <select
          value={activeCaseId}
          onChange={(e) => setActiveCaseId(e.target.value)}
          className="w-full bg-obsidian-950 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
        >
          {cases.length === 0 && <option value="">No cases available</option>}
          {cases.map((c) => (
            <option key={c.id} value={c.id}>
              {c.case_number ? `[${c.case_number}] ` : ''}
              {c.title}
            </option>
          ))}
        </select>
      </div>

      {/* Nav links */}
      <nav className="flex-1 overflow-y-auto p-3 space-y-1">
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                isActive
                  ? 'bg-sky-500/15 text-sky-300 border border-sky-500/30'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent'
              }`
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      {/* User profile footer */}
      <div className="p-3 border-t border-slate-800/80 bg-obsidian-950/50">
        <div className="text-xs font-medium text-slate-100 truncate">{user?.full_name}</div>
        <div className="text-[11px] text-slate-400 truncate mb-2">{user?.email}</div>
        <div className="flex items-center justify-between gap-2">
          <RoleBadge role={user?.role} />
          <button
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-rose-300 transition px-2 py-1 rounded hover:bg-rose-500/10"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-obsidian-950 forensic-grid-bg text-slate-100">
      <FictionalBanner />
      <div className="flex-1 flex min-h-0">
        {/* Desktop sidebar */}
        <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-[calc(100vh-30px)]">
          {sidebarContent}
        </aside>

        {/* Mobile sidebar drawer */}
        {sidebarOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div className="w-72 h-full shadow-2xl">{sidebarContent}</div>
            <div className="flex-1 bg-black/60" onClick={() => setSidebarOpen(false)} />
          </div>
        )}

        {/* Main area */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Mobile top header */}
          <header className="lg:hidden flex items-center justify-between px-4 py-3 border-b border-slate-800 bg-obsidian-900">
            <button onClick={() => setSidebarOpen(true)} className="text-slate-300">
              <Menu className="w-5 h-5" />
            </button>
            <span className="font-semibold text-sm text-white">ForensicQuery</span>
            <RoleBadge role={user?.role} />
          </header>

          <main className="flex-1 p-4 sm:p-6 lg:p-7 max-w-[1440px] w-full mx-auto">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
