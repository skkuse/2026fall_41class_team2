import { createClient, type Session } from '@supabase/supabase-js';
import { env } from '@/env';
import { AuthFailure, type AuthAdapter, type AuthSession } from './adapter';

const toSession = (s: Session | null): AuthSession | null =>
  s ? { accessToken: s.access_token, email: s.user.email ?? '', expiresAt: s.expires_at ?? null } : null;

export function createSupabaseAdapter(): AuthAdapter {
  // supabase-js는 OTP 요청·확인, 세션, 토큰 갱신에만 쓴다 (README 5.2).
  const supabase = createClient(env.supabaseUrl, env.supabaseAnonKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false },
  });

  return {
    async getSession() {
      const { data } = await supabase.auth.getSession();
      return toSession(data.session);
    },
    onChange(cb) {
      const { data } = supabase.auth.onAuthStateChange((_event, session) => cb(toSession(session)));
      return () => data.subscription.unsubscribe();
    },
    async sendOtp(email) {
      const { error } = await supabase.auth.signInWithOtp({ email, options: { shouldCreateUser: true } });
      if (error) throw new AuthFailure(error.message);
    },
    async verifyOtp(email, token) {
      const { data, error } = await supabase.auth.verifyOtp({ email, token, type: 'email' });
      if (error || !data.session) throw new AuthFailure(error?.message ?? 'no session');
      return toSession(data.session)!;
    },
    async signOut() {
      await supabase.auth.signOut({ scope: 'local' });
    },
    async getAccessToken() {
      const { data } = await supabase.auth.getSession();
      let session = data.session;
      // 만료 60초 전이면 미리 갱신한다.
      if (session?.expires_at && session.expires_at * 1000 - Date.now() < 60_000) {
        const refreshed = await supabase.auth.refreshSession();
        session = refreshed.data.session ?? session;
      }
      return session?.access_token ?? null;
    },
  };
}
