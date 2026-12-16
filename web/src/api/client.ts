import createClient, { type Middleware } from 'openapi-fetch';
import { apiOrigin } from '@/env';
import { authBridge } from './authBridge';
import { ApiError, errorFromBody, FALLBACK_MESSAGE, isAuthExpired, toApiError } from './errors';
import type { paths } from './schema';

const authMiddleware: Middleware = {
  async onRequest({ request }) {
    const token = await authBridge.getToken();
    if (token) request.headers.set('Authorization', `Bearer ${token}`);
    return request;
  },
  async onResponse({ response }) {
    if (response.status === 401) {
      const err = await toApiError(response);
      if (isAuthExpired(err.code, 401)) authBridge.onUnauthorized(err.code);
    }
    return response;
  },
};

/** openapi-fetch + 토큰 주입 + 오류 변환 (README 12.5). */
export const api = createClient<paths>({
  baseUrl: apiOrigin,
  // 시험(MSW)이 전역 fetch를 바꿀 수 있도록 호출할 때마다 읽는다.
  fetch: (input: Request) => globalThis.fetch(input),
});
api.use(authMiddleware);

type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/** openapi-fetch 결과를 데이터로 풀고, 오류면 ApiError를 던진다. */
export async function unwrap<T>(p: Promise<FetchResult<T>>): Promise<T> {
  let result: FetchResult<T>;
  try {
    result = await p;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError('network', FALLBACK_MESSAGE, 0);
  }
  const { data, error, response } = result;
  if (!response.ok || error !== undefined) {
    throw errorFromBody(error, response.status);
  }
  return data as T;
}
