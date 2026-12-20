import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiRequest } from '../api/client';
import { useAuth } from './AuthContext';

const CaseContext = createContext(null);

export function CaseProvider({ children }) {
  const { user } = useAuth();
  const [cases, setCases] = useState([]);
  const [activeCaseId, setActiveCaseIdState] = useState(localStorage.getItem('fq_active_case') || '');
  const [loadingCases, setLoadingCases] = useState(false);

  const setActiveCaseId = useCallback((id) => {
    setActiveCaseIdState(id || '');
    if (id) localStorage.setItem('fq_active_case', id);
    else localStorage.removeItem('fq_active_case');
  }, []);

  const refreshCases = useCallback(async () => {
    if (!user) {
      setCases([]);
      return [];
    }
    setLoadingCases(true);
    try {
      const list = await apiRequest('/api/cases');
      setCases(list);
      if (list.length > 0) {
        const stored = localStorage.getItem('fq_active_case');
        const exists = list.some((c) => c.id === stored);
        if (!exists) {
          const demo = list.find((c) => c.case_number === 'UT-2026-014') || list[0];
          setActiveCaseId(demo.id);
        }
      } else {
        setActiveCaseId('');
      }
      return list;
    } catch {
      return [];
    } finally {
      setLoadingCases(false);
    }
  }, [user, setActiveCaseId]);

  useEffect(() => {
    refreshCases();
  }, [refreshCases]);

  const activeCase = cases.find((c) => c.id === activeCaseId) || null;

  return (
    <CaseContext.Provider
      value={{ cases, activeCase, activeCaseId, setActiveCaseId, refreshCases, loadingCases }}
    >
      {children}
    </CaseContext.Provider>
  );
}

export function useCases() {
  return useContext(CaseContext);
}
