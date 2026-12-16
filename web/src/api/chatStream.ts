import { fetchEventSource } from '@microsoft/fetch-event-source';
import { env } from '@/env';
import { authBridge } from './authBridge';
import { ApiError, FALLBACK_MESSAGE, isAuthExpired, toApiError } from './errors';
import type { ChatEvent, ChatEventName } from './types';

const EVENT_NAMES: ChatEventName[] = [
  'status',
  'question',
  'result',
  'citation',
  'needs_check',
  'token',
  'memory',
  'done',
  'error',
];

/** SSE 한 줄을 생성 타입의 판별 유니온으로 바꾼다. 모르는 이벤트·깨진 JSON은 null. */
export function parseChatEvent(event: string, data: string): ChatEvent | null {
  if (!EVENT_NAMES.includes(event as ChatEventName)) return null;
  try {
    return { event, data: JSON.parse(data) } as ChatEvent;
  } catch {
    return null;
  }
}

class StopStream extends Error {}

/**
 * POST /graduation/chat (README 8.3, 12.6).
 * 스트림 전 JSON 오류는 ApiError로 던지고, 자동 재연결은 끈다(질문이 두 번 세어지지 않게).
 */
export async function streamChat(
  message: string,
  onEvent: (e: ChatEvent) => void,
  opts: { signal?: AbortSignal } = {},
): Promise<void> {
  const token = await authBridge.getToken();
  let finished = false;
  let opened = false;
  try {
    await fetchEventSource(`${env.apiUrl}/graduation/chat`, {
      method: 'POST',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify({ message }),
      openWhenHidden: true,
      signal: opts.signal,
      fetch: (input, init) => globalThis.fetch(input, init),
      async onopen(res) {
        opened = true;
        if (!res.ok) {
          const err = await toApiError(res);
          if (isAuthExpired(err.code, res.status)) authBridge.onUnauthorized(err.code);
          throw err;
        }
        const type = res.headers.get('content-type') ?? '';
        if (!type.includes('text/event-stream')) throw new ApiError('internal', FALLBACK_MESSAGE, res.status);
      },
      onmessage(ev) {
        if (!ev.event && !ev.data) return; // 주석(: ping)
        const parsed = parseChatEvent(ev.event || 'message', ev.data);
        if (!parsed) return;
        onEvent(parsed);
        if (parsed.event === 'done' || parsed.event === 'error') finished = true;
      },
      onclose() {
        // 서버가 done/error 없이 닫으면 오류로 본다. 다시 연결하지 않는다.
        if (!finished) throw new StopStream('closed');
      },
      onerror(err) {
        throw err;
      },
    });
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (opts.signal?.aborted) return;
    if (!opened) throw new ApiError('network', FALLBACK_MESSAGE, 0);
    if (e instanceof StopStream || !finished) {
      onEvent({ event: 'error', data: { code: 'internal', message: FALLBACK_MESSAGE } });
      return;
    }
  }
}
