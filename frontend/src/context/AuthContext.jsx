import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiRequest, getToken, setToken } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadMe = useCallback(async () => {
    const tok = getToken();
    if (!tok) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest('/api/auth/me');
      setUser(me);
    } catch {
      setToken('');
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMe();
    const onUnauth = () => {
      setToken('');
      setUser(null);
    };
    window.addEventListener('fq-unauthorized', onUnauth);
    return () => window.removeEventListener('fq-unauthorized', onUnauth);
  }, [loadMe]);

  const login = async (email, password) => {
    const data = await apiRequest('/api/auth/login', {
      method: 'POST',
      body: { email, password },
    });
    setToken(data.access_token);
    setUser(data.user);
    return data.user;
  };

  const register = async (email, full_name, password, role = 'investigator') => {
    const data = await apiRequest('/api/auth/register', {
      method: 'POST',
      body: { email, full_name, password, role },
    });
    setToken(data.access_token);
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setToken('');
    setUser(null);
  };

  const canWrite = user ? ['admin', 'lead', 'investigator'].includes(user.role) : false;
  const isAdminOrLead = user ? ['admin', 'lead'].includes(user.role) : false;
  const isAdmin = user ? user.role === 'admin' : false;

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, logout, refreshUser: loadMe, setUser, canWrite, isAdminOrLead, isAdmin }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
