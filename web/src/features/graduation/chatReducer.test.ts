// 졸업요건 진단 채팅 스트림 리듀서 (README 8.3, 12.6) — M-07, M-08, M-10
import { describe, expect, it } from 'vitest';
import type { ChatEvent, ResultData } from '@/api/types';
import { CITATION, fakeDiagnosis, fakeRoadmap, seedHistory } from '@/mocks/fixtures';
import {
  chatReducer,
  historyToTurns,
  initialChatState,
  type AssistantTurn,
  type ChatState,
} from './chatReducer';

const send = (s: ChatState = initialChatState) =>
  chatReducer(s, { type: 'send', text: '졸업까지 뭐가 남았어?', id: 't1' });
const ev = (s: ChatState, event: ChatEvent) => chatReducer(s, { type: 'event', event });
const result = (r: Partial<ResultData>): ResultData => ({
  diagnosis: null,
  roadmap: null,
  claim: null,
  infeasible: null,
  ...r,
});
const last = (s: ChatState) => s.turns[s.turns.length - 1] as AssistantTurn;

describe('chatReducer', () => {
  it('send: 학생 말풍선과 스트리밍 중인 답 풍선을 더한다', () => {
    const s = send();
    expect(s.phase).toBe('streaming');
    expect(s.turns.map((t) => t.role)).toEqual(['user', 'assistant']);
    expect(last(s).phase).toBe('streaming');
  });

  it('status: 진행 상태를 바꾼다', () => {
    const s = ev(send(), { event: 'status', data: { stage: 'diagnosing', text: '졸업요건을 진단하는 중' } });
    expect(last(s).status?.text).toBe('졸업요건을 진단하는 중');
  });

  it('question: 빠진 정보 질문과 빠른 입력 칩을 담는다 (빠진 정보를 먼저 묻기)', () => {
    const s = ev(send(), {
      event: 'question',
      data: {
        missing: ['target_semester'],
        text: '목표 졸업 학기를 알려 주세요',
        options: ['2030-1', '2030-2'],
      },
    });
    expect(last(s).question?.options).toEqual(['2030-1', '2030-2']);
  });

  it('result: 진단·로드맵 결과를 합친다 (M-07, M-10)', () => {
    let s = ev(send(), { event: 'result', data: result({ diagnosis: fakeDiagnosis() }) });
    s = ev(s, { event: 'result', data: result({ roadmap: fakeRoadmap() }) });
    expect(last(s).result?.diagnosis?.total_required).toBe(130);
    expect(last(s).result?.roadmap?.plan_id).toBe('plan-0001');
  });

  it('citation: 근거 조항을 중복 없이 더한다 (M-08)', () => {
    let s = ev(send(), { event: 'citation', data: { items: [CITATION] } });
    s = ev(s, { event: 'citation', data: { items: [CITATION] } });
    expect(last(s).citations).toHaveLength(1);
  });

  it('needs_check: 확인 필요 목록을 담는다', () => {
    const s = ev(send(), {
      event: 'needs_check',
      data: { items: [{ target: 'evaluation:x', reason: '직접 확인' }] },
    });
    expect(last(s).needsCheck[0].reason).toBe('직접 확인');
  });

  it('token: 설명 글 조각을 이어 붙인다', () => {
    let s = ev(send(), { event: 'token', data: { text: '2024학번 ' } });
    s = ev(s, { event: 'token', data: { text: '기준으로' } });
    expect(last(s).text).toBe('2024학번 기준으로');
  });

  it('토큰을 받은 뒤 writing 상태가 다시 오면 설명 글을 비운다 (code_text 교체)', () => {
    let s = ev(send(), { event: 'status', data: { stage: 'writing', text: '설명을 쓰는 중' } });
    s = ev(s, { event: 'token', data: { text: '틀린 숫자 12학점' } });
    s = ev(s, { event: 'status', data: { stage: 'writing', text: '다시 쓰는 중' } });
    expect(last(s).text).toBe('');
    s = ev(s, { event: 'token', data: { text: '코드가 만든 글' } });
    expect(last(s).text).toBe('코드가 만든 글');
  });

  it('토큰 전의 writing 상태는 글을 비우지 않는다', () => {
    const s = ev(send(), { event: 'status', data: { stage: 'writing', text: '설명을 쓰는 중' } });
    expect(last(s).text).toBe('');
    expect(last(s).sawToken).toBe(false);
  });

  it('memory: 기억 제안을 칩으로 담는다', () => {
    const s = ev(send(), {
      event: 'memory',
      data: { proposals: [{ category: 'fact', key: null, content: 'AI 연구실에 관심', value: null }] },
    });
    expect(last(s).memory[0].content).toBe('AI 연구실에 관심');
  });

  it('done: 끝나고 남은 질문 수와 msg_id를 기록한다', () => {
    let s = ev(send(), { event: 'token', data: { text: '글' } });
    s = ev(s, { event: 'done', data: { msg_id: 77, chat_remaining_today: 16, text_source: 'code_text' } });
    expect(s.phase).toBe('done');
    expect(s.remaining).toBe(16);
    expect(last(s).msgId).toBe(77);
    expect(last(s).done?.text_source).toBe('code_text');
    expect(last(s).text).toBe('글');
  });

  it('스트림 중 error: 받은 글을 남기고 오류로 끝낸다', () => {
    let s = ev(send(), { event: 'result', data: result({ diagnosis: fakeDiagnosis() }) });
    s = ev(s, { event: 'token', data: { text: '2024학번 기준으로 ' } });
    s = ev(s, { event: 'error', data: { code: 'internal', message: '잠시 후 다시 시도해 주세요' } });
    expect(s.phase).toBe('error');
    expect(last(s).error).toEqual({ kind: 'mid', code: 'internal', message: '잠시 후 다시 시도해 주세요' });
    expect(last(s).text).toBe('2024학번 기준으로 ');
    expect(last(s).result?.diagnosis).toBeTruthy();
  });

  it('스트림 전 JSON 오류(429): 오류로 끝내고 남은 질문을 0으로 둔다', () => {
    const s = chatReducer(send(), {
      type: 'preError',
      code: 'chat_limit_exceeded',
      message: '오늘 질문을 모두 썼어요.',
    });
    expect(s.phase).toBe('error');
    expect(s.remaining).toBe(0);
    expect(last(s).error?.kind).toBe('pre');
  });

  it('스트림 전 JSON 오류(422 input_too_long)는 남은 질문 수를 바꾸지 않는다', () => {
    const s = chatReducer(
      { ...send(), remaining: 5 },
      { type: 'preError', code: 'input_too_long', message: '500자까지' },
    );
    expect(s.remaining).toBe(5);
    expect(last(s).error?.code).toBe('input_too_long');
  });

  it('history: 지난 대화의 payload(result·citation·needs_check)를 되살린다', () => {
    const turns = historyToTurns(seedHistory(Date.now()));
    expect(turns).toHaveLength(2);
    const a = turns[1] as AssistantTurn;
    expect(a.result?.diagnosis?.admission_year).toBe(2024);
    expect(a.citations).toHaveLength(1);
    expect(a.needsCheck).toHaveLength(1);
    expect(a.phase).toBe('done');
  });
});
