import React from 'react';

const STATEMENT_MAP = {
  documented_fact: {
    label: 'Documented Fact',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  },
  inference: {
    label: 'Inference',
    cls: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
  },
  contradiction: {
    label: 'Contradiction',
    cls: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  },
  missing_information: {
    label: 'Missing Information',
    cls: 'bg-rose-500/15 text-rose-300 border-rose-500/35',
  },
};

const CASE_STATUS_MAP = {
  open: { label: 'Open', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  in_review: { label: 'In Review', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  closed: { label: 'Closed', cls: 'bg-slate-500/20 text-slate-300 border-slate-500/30' },
  archived: { label: 'Archived', cls: 'bg-slate-700/40 text-slate-400 border-slate-600/40' },
};

const DOC_STATUS_MAP = {
  uploading: { label: 'Uploading', cls: 'bg-sky-500/15 text-sky-300 border-sky-500/30' },
  extracting: { label: 'Extracting', cls: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30' },
  chunking: { label: 'Chunking', cls: 'bg-violet-500/15 text-violet-300 border-violet-500/30' },
  embedding: { label: 'Embedding', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  ready: { label: 'Ready', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  failed: { label: 'Failed', cls: 'bg-rose-500/15 text-rose-300 border-rose-500/35' },
};

const ROLE_MAP = {
  admin: { label: 'Admin', cls: 'bg-violet-500/20 text-violet-300 border-violet-500/40' },
  lead: { label: 'Lead Investigator', cls: 'bg-sky-500/20 text-sky-300 border-sky-500/40' },
  investigator: { label: 'Investigator', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  reviewer: { label: 'Reviewer (Read-only)', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
};

export function StatementBadge({ type }) {
  const cfg = STATEMENT_MAP[type] || STATEMENT_MAP.inference;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
}

export function CaseStatusBadge({ status }) {
  const cfg = CASE_STATUS_MAP[status] || CASE_STATUS_MAP.open;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
}

export function DocStatusBadge({ status }) {
  const cfg = DOC_STATUS_MAP[status] || DOC_STATUS_MAP.uploading;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
}

export function RoleBadge({ role }) {
  const cfg = ROLE_MAP[role] || ROLE_MAP.investigator;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
}
