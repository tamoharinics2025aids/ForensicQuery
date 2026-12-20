import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  FileText,
  ShieldCheck,
  ShieldAlert,
  Trash2,
  Download,
  Loader2,
  AlertTriangle,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import { apiRequest, downloadAuthenticatedFile, uploadDocumentWithProgress } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCases } from '../context/CaseContext';
import { useToast } from '../context/ToastContext';
import { DocStatusBadge } from '../components/StatusBadge';

const ACCEPTED = '.pdf,.docx,.txt,.csv,.json,.png,.jpg,.jpeg,.webp';

function formatBytes(bytes) {
  if (!bytes) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function DocumentsPage() {
  const { canWrite } = useAuth();
  const { activeCase, activeCaseId, refreshCases } = useCases();
  const { toast, confirm } = useToast();
  const inputRef = useRef(null);

  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [category, setCategory] = useState('auto');
  const [dragging, setDragging] = useState(false);
  const [queue, setQueue] = useState([]); // { id, name, progress, stage, error }
  const [verifyResults, setVerifyResults] = useState({}); // docId -> result

  const loadDocs = useCallback(async () => {
    if (!activeCaseId) {
      setDocs([]);
      return;
    }
    setLoading(true);
    try {
      const list = await apiRequest(`/api/cases/${activeCaseId}/documents`);
      setDocs(list);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [activeCaseId, toast]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  const processFiles = async (fileList) => {
    if (!activeCaseId) {
      toast('Please select or create a case first.', 'warning');
      return;
    }
    if (!canWrite) {
      toast('Reviewers have read-only access and cannot upload documents.', 'warning');
      return;
    }
    const files = Array.from(fileList || []);
    if (!files.length) return;

    const newItems = files.map((f, idx) => ({
      id: `${Date.now()}_${idx}`,
      name: f.name,
      progress: 0,
      stage: 'uploading',
      error: null,
    }));
    setQueue((prev) => [...newItems, ...prev]);

    for (let i = 0; i < files.length; i += 1) {
      const file = files[i];
      const itemId = newItems[i].id;
      const updateItem = (patch) =>
        setQueue((prev) => prev.map((it) => (it.id === itemId ? { ...it, ...patch } : it)));

      try {
        const res = await uploadDocumentWithProgress(activeCaseId, file, category, (pct) => {
          updateItem({
            progress: pct,
            stage: pct < 100 ? 'uploading' : 'extracting',
          });
        });
        if (res.status === 'ready') {
          updateItem({ progress: 100, stage: 'ready', error: null });
          toast(`Indexed "${res.original_name}" (${res.page_count} pages, ${res.chunk_count} chunks).`, 'success');
        } else {
          updateItem({ progress: 100, stage: 'failed', error: res.error_message || 'Processing failed' });
          toast(`Failed "${res.original_name}": ${res.error_message}`, 'error');
        }
      } catch (err) {
        updateItem({ progress: 100, stage: 'failed', error: err.message });
        toast(`Upload failed for "${file.name}": ${err.message}`, 'error');
      }
    }

    await loadDocs();
    await refreshCases();
  };

  const handleVerify = async (doc) => {
    try {
      const res = await apiRequest(`/api/cases/${activeCaseId}/documents/${doc.id}/verify-integrity`);
      setVerifyResults((prev) => ({ ...prev, [doc.id]: res }));
      toast(res.message, res.match ? 'success' : 'error');
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  const handleDelete = async (doc) => {
    const ok = await confirm({
      title: 'Delete Document?',
      message: `Remove "${doc.original_name}" and all its indexed chunks from this case?`,
      confirmLabel: 'Delete',
      danger: true,
    });
    if (!ok) return;
    try {
      await apiRequest(`/api/cases/${activeCaseId}/documents/${doc.id}`, { method: 'DELETE' });
      toast(`Deleted "${doc.original_name}".`, 'success');
      await loadDocs();
      await refreshCases();
    } catch (err) {
      toast(err.message, 'error');
    }
  };

  if (!activeCaseId) {
    return (
      <div className="glass-panel rounded-xl p-10 text-center text-slate-300">
        Please select or create a case to upload and inspect evidence documents.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Evidence Documents</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Case: <span className="text-sky-300 font-medium">{activeCase?.title}</span> · SHA-256 hashed on ingest.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-400">Category on upload:</span>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="bg-obsidian-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 focus:outline-none focus:border-sky-500"
          >
            <option value="auto">Auto-detect</option>
            <option value="report">Report</option>
            <option value="statement">Witness Statement</option>
            <option value="log">Access / System Log</option>
            <option value="email">Email Record</option>
            <option value="notes">Investigator Notes</option>
            <option value="other">Other</option>
          </select>
        </div>
      </div>

      {/* Drag and drop zone */}
      {canWrite ? (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            processFiles(e.dataTransfer.files);
          }}
          onClick={() => inputRef.current?.click()}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition ${
            dragging
              ? 'border-sky-400 bg-sky-500/10'
              : 'border-slate-700 bg-obsidian-900/60 hover:border-sky-500/60 hover:bg-obsidian-900'
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={ACCEPTED}
            className="hidden"
            onChange={(e) => {
              processFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <UploadCloud className="w-10 h-10 text-sky-400 mx-auto mb-3" />
          <p className="text-sm font-medium text-white">
            Drag & drop multiple evidence files here, or click to browse
          </p>
          <p className="text-xs text-slate-400 mt-1">
            Supports PDF, DOCX, TXT, CSV, JSON, PNG, JPG (max 25 MB each) · Pipeline: Uploading → Extracting → Chunking → Embedding → Ready
          </p>
        </div>
      ) : (
        <div className="p-3 rounded-lg border border-amber-500/35 bg-amber-500/10 text-xs text-amber-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          You are signed in as Reviewer (read-only). Uploading and deleting documents are disabled.
        </div>
      )}

      {/* Active upload queue */}
      {queue.length > 0 && (
        <div className="glass-panel rounded-xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Upload & Ingestion Status
            </h3>
            <button onClick={() => setQueue([])} className="text-xs text-slate-400 hover:text-white">
              Clear
            </button>
          </div>
          {queue.map((item) => (
            <div key={item.id} className="p-3 rounded-lg bg-obsidian-950 border border-slate-800 space-y-1.5">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-medium text-slate-200 truncate">{item.name}</span>
                <DocStatusBadge status={item.stage} />
              </div>
              <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    item.stage === 'failed'
                      ? 'bg-rose-500'
                      : item.stage === 'ready'
                      ? 'bg-emerald-500'
                      : 'bg-sky-500'
                  }`}
                  style={{ width: `${item.progress}%` }}
                />
              </div>
              <div className="text-[11px] text-slate-500 flex items-center gap-1.5">
                {item.stage === 'uploading' && 'Uploading file bytes...'}
                {item.stage === 'extracting' && 'Extracting text, chunking (~500 tokens), & embedding...'}
                {item.stage === 'ready' && (
                  <span className="text-emerald-400 inline-flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Ready for investigation
                  </span>
                )}
                {item.stage === 'failed' && (
                  <span className="text-rose-400 inline-flex items-center gap-1">
                    <XCircle className="w-3.5 h-3.5" /> {item.error}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Documents table */}
      <div className="glass-panel rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-obsidian-950/70 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-3 px-4">Document</th>
                <th className="py-3 px-3">Type / Cat</th>
                <th className="py-3 px-3">Pages / Chunks</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-3">SHA-256 Fingerprint</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-xs">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400">
                    <Loader2 className="w-5 h-5 animate-spin inline mr-2" />
                    Loading documents...
                  </td>
                </tr>
              ) : docs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400">
                    No documents uploaded to this case yet.
                  </td>
                </tr>
              ) : (
                docs.map((doc) => {
                  const vr = verifyResults[doc.id];
                  return (
                    <tr key={doc.id} className="hover:bg-slate-800/30 transition">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2">
                          <FileText className="w-4 h-4 text-sky-400 shrink-0" />
                          <div className="min-w-0">
                            <div className="font-medium text-slate-100 truncate max-w-[260px]">
                              {doc.original_name}
                            </div>
                            <div className="text-[11px] text-slate-500">
                              {formatBytes(doc.file_size)} · {new Date(doc.uploaded_at).toLocaleString()}
                            </div>
                            {doc.error_message && (
                              <div className="text-[11px] text-rose-400 mt-0.5">{doc.error_message}</div>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        <span className="uppercase font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                          {doc.file_type}
                        </span>
                        <div className="text-[11px] text-slate-400 capitalize mt-0.5">{doc.category}</div>
                      </td>
                      <td className="py-3 px-3 font-mono text-slate-300">
                        {doc.page_count}p / {doc.chunk_count}c
                      </td>
                      <td className="py-3 px-3">
                        <DocStatusBadge status={doc.status} />
                      </td>
                      <td className="py-3 px-3">
                        <div className="font-mono text-[10px] text-slate-400 truncate max-w-[180px]" title={doc.sha256}>
                          {doc.sha256.slice(0, 20)}...
                        </div>
                        {vr && (
                          <div
                            className={`inline-flex items-center gap-1 mt-1 text-[10px] font-medium ${
                              vr.match ? 'text-emerald-400' : 'text-rose-400'
                            }`}
                          >
                            {vr.match ? (
                              <ShieldCheck className="w-3 h-3" />
                            ) : (
                              <ShieldAlert className="w-3 h-3" />
                            )}
                            {vr.match ? 'MATCH' : 'MISMATCH'}
                          </div>
                        )}
                      </td>
                      <td className="py-3 px-4 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() => handleVerify(doc)}
                            className="px-2.5 py-1 rounded-lg border border-emerald-500/35 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 text-[11px] font-medium transition"
                            title="Recompute SHA-256 hash from stored file"
                          >
                            Verify integrity
                          </button>
                          <button
                            onClick={() =>
                              downloadAuthenticatedFile(
                                `/api/cases/${activeCaseId}/documents/${doc.id}/download`,
                                doc.original_name
                              ).catch((e) => toast(e.message, 'error'))
                            }
                            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
                            title="Download original file"
                          >
                            <Download className="w-3.5 h-3.5" />
                          </button>
                          {canWrite && (
                            <button
                              onClick={() => handleDelete(doc)}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-300 hover:bg-rose-500/10"
                              title="Delete document"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
