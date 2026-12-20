import React, { createContext, useCallback, useContext, useState } from 'react';
import { CheckCircle2, AlertTriangle, Info, X, XCircle } from 'lucide-react';

const ToastContext = createContext(null);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const [confirmState, setConfirmState] = useState(null);

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback((message, type = 'info', duration = 4200) => {
    const id = `${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev.slice(-4), { id, message, type }]);
    if (duration > 0) {
      setTimeout(() => dismiss(id), duration);
    }
  }, [dismiss]);

  const confirm = useCallback(({ title = 'Confirm Action', message, confirmLabel = 'Confirm', danger = false }) => {
    return new Promise((resolve) => {
      setConfirmState({ title, message, confirmLabel, danger, resolve });
    });
  }, []);

  const handleConfirmChoice = (choice) => {
    if (confirmState?.resolve) confirmState.resolve(choice);
    setConfirmState(null);
  };

  const iconFor = (type) => {
    if (type === 'success') return <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />;
    if (type === 'error') return <XCircle className="w-4 h-4 text-rose-400 shrink-0" />;
    if (type === 'warning') return <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />;
    return <Info className="w-4 h-4 text-sky-400 shrink-0" />;
  };

  const ringFor = (type) => {
    if (type === 'success') return 'border-emerald-500/40 bg-emerald-950/90';
    if (type === 'error') return 'border-rose-500/40 bg-rose-950/90';
    if (type === 'warning') return 'border-amber-500/40 bg-amber-950/90';
    return 'border-sky-500/40 bg-slate-900/95';
  };

  return (
    <ToastContext.Provider value={{ toast, confirm }}>
      {children}

      {/* Toast stack */}
      <div className="fixed bottom-4 right-4 z-[90] flex flex-col gap-2 max-w-sm w-full pointer-events-none px-3 sm:px-0">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-start gap-2.5 p-3 rounded-lg border shadow-xl text-sm text-slate-100 backdrop-blur-md ${ringFor(t.type)}`}
          >
            <div className="mt-0.5">{iconFor(t.type)}</div>
            <div className="flex-1 leading-snug">{t.message}</div>
            <button onClick={() => dismiss(t.id)} className="text-slate-400 hover:text-slate-100">
              <X className="w-4 h-4" />
            </button>
          </div>
        ))}
      </div>

      {/* Confirmation dialog */}
      {confirmState && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-700 bg-obsidian-850 p-5 shadow-2xl">
            <h3 className="text-base font-semibold text-white">{confirmState.title}</h3>
            <p className="mt-2 text-sm text-slate-300 leading-relaxed">{confirmState.message}</p>
            <div className="mt-5 flex justify-end gap-2.5">
              <button
                onClick={() => handleConfirmChoice(false)}
                className="px-3.5 py-2 text-sm rounded-lg border border-slate-700 text-slate-300 hover:bg-slate-800 transition"
              >
                Cancel
              </button>
              <button
                onClick={() => handleConfirmChoice(true)}
                className={`px-3.5 py-2 text-sm font-medium rounded-lg transition ${
                  confirmState.danger
                    ? 'bg-rose-600 hover:bg-rose-500 text-white'
                    : 'bg-sky-600 hover:bg-sky-500 text-white'
                }`}
              >
                {confirmState.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
