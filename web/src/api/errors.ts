import type { ErrorCode } from './types';

export const FALLBACK_MESSAGE = '잠시 후 다시 시도해 주세요';

/** 서버 오류 `{"error":{"code","message","details?"}}`를 화면용으로 바꾼 것 (README 12.5). */
export class ApiError extends Error {
  readonly code: ErrorCode | 'network' | string;
  readonly status: number;
  readonly details?: Record<string, unknown> | null;

  constructor(code: string, message: string, status: number, details?: Record<string, unknown> | null) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}

export function errorFromBody(body: unknown, status: number): ApiError {
  if (body && typeof body === 'object' && 'error' in body) {
    const err = (
      body as { error?: { code?: string; message?: string; details?: Record<string, unknown> | null } }
    ).error;
    if (err && typeof err.code === 'string') {
      return new ApiError(err.code, err.message || FALLBACK_MESSAGE, status, err.details ?? null);
    }
  }
  return new ApiError(status === 401 ? 'unauthorized' : 'internal', FALLBACK_MESSAGE, status);
}

export async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown;
  try {
    body = await res.clone().json();
  } catch {
    body = null;
  }
  return errorFromBody(body, res.status);
}

export function errorMessage(e: unknown): string {
  if (isApiError(e)) return e.message;
  return FALLBACK_MESSAGE;
}

export const isAuthExpired = (code: string, status: number) =>
  status === 401 && (code === 'unauthorized' || code === 'session_expired');
