import { AuthFailure, type AuthAdapter, type AuthSession } from './adapter';

const KEY = 'skkey-mock-session';
export const MOCK_EMAIL = 'student@g.skku.edu';

function read(): AuthSession | null | undefined {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw === null) return undefined;
    return raw === 'null' ? null : (JSON.parse(raw) as AuthSession);
  } catch {
    return undefined;
  }
}

function write(s: AuthSession | null) {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* 저장소를 못 쓰면 메모리만 */
  }
}

/** VITE_MOCK=1: 백엔드·Supabase 없이 가짜 로그인 세션. 코드 000000은 실패, 나머지 6자리는 성공. */
export function createMockAdapter(
  opts: { signedIn?: boolean; email?: string; persist?: boolean } = {},
): AuthAdapter {
  const persist = opts.persist ?? true;
  const initial: AuthSession | null =
    (persist ? read() : undefined) ??
    (opts.signedIn === false ? null : { accessToken: 'mock-token', email: opts.email ?? MOCK_EMAIL });
  let session = initial;
  const listeners = new Set<(s: AuthSession | null) => void>();
  const set = (s: AuthSession | null) => {
    session = s;
    if (persist) write(s);
    listeners.forEach((l) => l(s));
  };
  return {
    async getSession() {
      return session;
    },
    onChange(cb) {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    async sendOtp() {
      await new Promise((r) => setTimeout(r, 200));
    },
    async verifyOtp(email, token) {
      if (!/^\d{6}$/.test(token) || token === '000000') throw new AuthFailure('invalid');
      const s = { accessToken: 'mock-token', email };
      set(s);
      return s;
    },
    async signOut() {
      set(null);
    },
    async getAccessToken() {
      return session?.accessToken ?? null;
    },
  };
}
