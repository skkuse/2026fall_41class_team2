/** 브라우저에 공개되는 환경 변수 (README 16.2). */
const raw = import.meta.env;

/** '/'처럼 경로만 주면 지금 페이지 주소 기준으로 바꾼다 (docker compose·Codespaces에서 개발 서버가 넘겨 줄 때). */
function absolute(url: string): string {
  if (!url.startsWith('/')) return url;
  return new URL(url, window.location.origin).href.replace(/\/+$/, '');
}

export const env = {
  apiUrl: (raw.VITE_API_URL as string | undefined)?.replace(/\/+$/, '') || 'http://localhost:8000/api/v1',
  supabaseUrl: absolute((raw.VITE_SUPABASE_URL as string | undefined) || 'http://127.0.0.1:54321'),
  supabaseAnonKey: (raw.VITE_SUPABASE_ANON_KEY as string | undefined) || '',
  mock: raw.VITE_MOCK === '1' || raw.VITE_MOCK === 'true',
};

/** openapi.json의 경로는 `/api/v1/...`로 시작하므로 openapi-fetch에는 그 앞부분(origin)만 준다. */
export const apiOrigin = env.apiUrl.replace(/\/api\/v1$/, '');
