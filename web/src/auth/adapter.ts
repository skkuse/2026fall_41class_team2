export type AuthSession = { accessToken: string; email: string; expiresAt?: number | null };

/** 인증 계층. 실제는 Supabase Auth(OTP), VITE_MOCK=1이면 가짜 세션. */
export interface AuthAdapter {
  getSession(): Promise<AuthSession | null>;
  onChange(cb: (s: AuthSession | null) => void): () => void;
  sendOtp(email: string): Promise<void>;
  verifyOtp(email: string, token: string): Promise<AuthSession>;
  signOut(): Promise<void>;
  getAccessToken(): Promise<string | null>;
}

export const ALLOWED_DOMAINS = ['skku.edu', 'g.skku.edu'];

export function isSchoolEmail(email: string): boolean {
  const m = /^[^\s@]+@([^\s@]+)$/.exec(email.trim().toLowerCase());
  return !!m && ALLOWED_DOMAINS.includes(m[1]);
}

export class AuthFailure extends Error {}
