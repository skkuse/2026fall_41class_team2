// 졸업요건 채팅 SSE 읽기 (README 8.3, 12.6): 이벤트 종류별, 오류 2종 — M-07
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { chatSteps, sseStream } from '@/mocks/chat';
import { setMockScenario } from '@/mocks/config';
import { API, apiError } from '@/mocks/handlers';
import { server } from '@/mocks/node';
import { authBridge } from './authBridge';
import { streamChat } from './chatStream';
import { ApiError } from './errors';
import type { ChatEvent } from './types';

authBridge.getToken = async () => 'test-token';

async function collect(message = '졸업까지 뭐가 남았어?') {
  const events: ChatEvent[] = [];
  await streamChat(message, (e) => events.push(e));
  return events;
}

describe('streamChat', () => {
  it('normal: status → result → citation → needs_check → token → done 순서로 받는다', async () => {
    const events = await collect();
    const names = events.map((e) => e.event);
    expect(names[0]).toBe('status');
    expect(names).toContain('result');
    expect(names.indexOf('result')).toBeLessThan(names.indexOf('token'));
    expect(names).toContain('citation');
    expect(names).toContain('needs_check');
    expect(names.at(-1)).toBe('done');
  });

  it('missing_target: question 이벤트 뒤 result 없이 done', async () => {
    setMockScenario('missing_target');
    const names = (await collect()).map((e) => e.event);
    expect(names).toContain('question');
    expect(names).not.toContain('result');
    expect(names.at(-1)).toBe('done');
  });

  it('memory_proposal: memory 이벤트를 받는다', async () => {
    setMockScenario('memory_proposal');
    const names = (await collect()).map((e) => e.event);
    expect(names).toContain('memory');
  });

  it('스트림 전 오류(429 chat_limit_exceeded)는 ApiError로 던진다', async () => {
    server.use(
      http.post(`${API}/graduation/chat`, () =>
        apiError(429, 'chat_limit_exceeded', '오늘 질문을 모두 썼어요.'),
      ),
    );
    await expect(collect()).rejects.toMatchObject({ code: 'chat_limit_exceeded', status: 429 });
  });

  it('스트림 전 오류(422 input_too_long)는 ApiError로 던진다', async () => {
    await expect(collect('가'.repeat(501))).rejects.toBeInstanceOf(ApiError);
  });

  it('스트림 중 error 이벤트는 이벤트로 전달하고 끝낸다(재연결 없음)', async () => {
    setMockScenario('error_midstream');
    let calls = 0;
    server.events.on('request:start', ({ request }) => {
      if (request.url.endsWith('/graduation/chat')) calls += 1;
    });
    const events = await collect();
    expect(events.at(-1)).toEqual({
      event: 'error',
      data: { code: 'internal', message: '잠시 후 다시 시도해 주세요' },
    });
    expect(events.some((e) => e.event === 'token')).toBe(true);
    expect(calls).toBe(1);
    server.events.removeAllListeners();
  });

  it('done 없이 연결이 끊기면 error 이벤트를 하나 만든다', async () => {
    const steps = chatSteps('normal', 'x', { msgId: 1, remaining: 1, roadmapId: 'p', timeoutMs: 0 }).filter(
      (s) => s.event !== 'done',
    );
    server.use(
      http.post(
        `${API}/graduation/chat`,
        () => new HttpResponse(sseStream(steps, 0), { headers: { 'Content-Type': 'text/event-stream' } }),
      ),
    );
    const events = await collect();
    expect(events.at(-1)?.event).toBe('error');
  });
});
