import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { authBridge } from '@/api/authBridge';
import type { AuthAdapter, AuthSession } from './adapter';

type AuthState = {
  status: 'loading' | 'signedIn' | 'signedOut';
  session: AuthSession | null;
  adapter: AuthAdapter;
  signOut: (opts?: { expired?: boolean }) => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ adapter, children }: { adapter: AuthAdapter; children: ReactNode }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [session, setSession] = useState<AuthSession | null>(null);
  const [status, setStatus] = useState<AuthState['status']>('loading');

  useEffect(() => {
    let alive = true;
    authBridge.getToken = () => adapter.getAccessToken();
    adapter.getSession().then((s) => {
      if (!alive) return;
      setSession(s);
      setStatus(s ? 'signedIn' : 'signedOut');
    });
    const off = adapter.onChange((s) => {
      setSession(s);
      setStatus(s ? 'signedIn' : 'signedOut');
    });
    return () => {
      alive = false;
      off();
    };
  }, [adapter]);

  const signOut = useCallback(
    async (opts?: { expired?: boolean }) => {
      await adapter.signOut();
      // 로그아웃하면 화면 캐시를 모두 비운다 (README 3.1-8, 12.5).
      queryClient.clear();
      setSession(null);
      setStatus('signedOut');
      navigate(opts?.expired ? '/login?expired=1' : '/login', { replace: true });
    },
    [adapter, navigate, queryClient],
  );

  useEffect(() => {
    let handling = false;
    authBridge.onUnauthorized = () => {
      if (handling) return;
      handling = true;
      void signOut({ expired: true }).finally(() => {
        handling = false;
      });
    };
  }, [adapter, signOut]);

  const value = useMemo(() => ({ status, session, adapter, signOut }), [status, session, adapter, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
