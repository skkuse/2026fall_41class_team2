/** 졸업요건 채팅 SSE 시나리오 (README 8.3, FakeAgent 9.1과 같은 이름). */
import type { components } from '@/api/schema';
import type { Scenario } from './config';
import { CITATION, CITATION_EVAL, fakeDiagnosis, fakeRoadmap } from './fixtures';

type S = components['schemas'];

export type Step = { event: string; data: unknown; wait?: number };

export const CODE_TEXT =
  '2024학번 기준으로 졸업까지 영역별 남은 학점은 전공코어 9학점, 글로벌 3학점입니다. 필수 과목 중 SWE3005(컴퓨터구조개론)를 아직 듣지 않았습니다. 1만라인프로젝트는 성적 조건이 있어 확인이 필요합니다.';

const LLM_TEXT =
  '2024학번 기준으로 보면 전공코어가 9학점, 글로벌 교양이 3학점 남았어요. 기초필수인 SWE3005 컴퓨터구조개론을 아직 듣지 않아서 다음 학기에 먼저 들어 두는 게 좋아요. 1만라인프로젝트는 지정 과목 성적 조건이 있어서 직접 확인이 필요합니다.';

function tokens(text: string, size = 14): Step[] {
  const out: Step[] = [];
  for (let i = 0; i < text.length; i += size)
    out.push({ event: 'token', data: { text: text.slice(i, i + size) } });
  return out;
}

const status = (stage: S['StatusData']['stage'], text: string): Step => ({
  event: 'status',
  data: { stage, text },
});

const NEEDS_CHECK: Step = {
  event: 'needs_check',
  data: {
    items: [
      {
        target: 'evaluation:ten_thousand_lines',
        reason: '성적 조건(지정 과목 2과목 이상 B 이상)은 직접 확인하세요',
      },
    ],
  },
};

const wantsRoadmap = (m: string) => /로드맵|졸업하려면|학기에|추천|들어|과목/.test(m) && !/남았/.test(m);

export function chatSteps(
  scenario: Scenario,
  message: string,
  ctx: { msgId: number; remaining: number; roadmapId: string; timeoutMs: number },
): Step[] {
  const done = (text_source: 'llm' | 'code_text'): Step => ({
    event: 'done',
    data: { msg_id: ctx.msgId, chat_remaining_today: ctx.remaining, text_source },
  });
  const head: Step[] = [status('reading', '이수 내역을 읽는 중')];

  switch (scenario) {
    case 'missing_target':
      return [
        ...head,
        {
          event: 'question',
          data: {
            missing: ['target_semester'],
            text: '목표 졸업 학기를 알려 주세요. 예: 2030년 1학기',
            options: ['2029-2', '2030-1', '2030-2', '2031-1'],
          },
        },
        done('code_text'),
      ];
    case 'timeout':
      return [
        ...head,
        status('diagnosing', '졸업요건을 진단하는 중'),
        { event: 'result', data: { diagnosis: fakeDiagnosis() } },
        {
          event: 'error',
          data: { code: 'timeout', message: '응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요.' },
          wait: ctx.timeoutMs,
        },
      ];
    case 'error_midstream':
      return [
        ...head,
        status('diagnosing', '졸업요건을 진단하는 중'),
        { event: 'result', data: { diagnosis: fakeDiagnosis() } },
        { event: 'citation', data: { items: [CITATION] } },
        status('writing', '설명을 쓰는 중'),
        { event: 'token', data: { text: '2024학번 기준으로 ' } },
        { event: 'error', data: { code: 'internal', message: '잠시 후 다시 시도해 주세요' } },
      ];
    case 'infeasible':
      return [
        ...head,
        status('diagnosing', '졸업요건을 진단하는 중'),
        status('planning', '로드맵을 만드는 중'),
        {
          event: 'result',
          data: {
            diagnosis: fakeDiagnosis(),
            infeasible: {
              conditions: ['전공심화 12학점을 2029년 2학기까지 배치하지 못했어요', '학기당 18학점 상한'],
              earliest_semester: '2030-1',
            },
          },
        },
        { event: 'citation', data: { items: [CITATION] } },
        NEEDS_CHECK,
        status('writing', '설명을 쓰는 중'),
        ...tokens(
          '목표 학기까지는 남은 전공심화 과목을 모두 배치할 수 없어요. 목표 학기를 2030년 1학기로 바꾸거나 학기당 학점을 늘릴까요?',
        ),
        done('llm'),
      ];
    case 'claim_match_conflict':
    case 'claim_mismatch': {
      const match = scenario === 'claim_match_conflict';
      const claim: S['ClaimCheck'] = {
        verdict: match ? 'match' : 'mismatch',
        course_code: 'SWE2010',
        claimed_area: 'lib_global',
        actual_area: match ? 'major_adv' : 'major_core',
        citations: [CITATION],
        rule_conflict: match,
      };
      return [
        ...head,
        status('checking_claim', '졸업 규정과 대조하는 중'),
        { event: 'result', data: { claim, diagnosis: fakeDiagnosis() } },
        { event: 'citation', data: { items: [CITATION] } },
        status('writing', '설명을 쓰는 중'),
        ...tokens(
          match
            ? '규정 원문에서 SWE2010을 글로벌 영역으로 인정하는 조항을 찾았어요. 이수 내역을 고치고 다시 진단했어요.'
            : '졸업 규정에서 SWE2010은 전공코어 과목이라 글로벌 영역으로 인정되지 않아요. 진단은 그대로 둡니다.',
        ),
        done('llm'),
      ];
    }
    case 'llm_down':
      return [
        ...head,
        status('diagnosing', '졸업요건을 진단하는 중'),
        { event: 'result', data: { diagnosis: fakeDiagnosis() } },
        { event: 'citation', data: { items: [CITATION, CITATION_EVAL] } },
        NEEDS_CHECK,
        status('writing', '설명을 쓰는 중'),
        ...tokens('2024학번 기준으로 보면 전공코어가 12학점'),
        // 숫자 검사에 걸려 서버가 code_text로 바꾼다: writing 상태가 다시 오면 글을 비운다.
        status('writing', '결과 글로 다시 쓰는 중'),
        ...tokens(CODE_TEXT, 20),
        done('code_text'),
      ];
    case 'memory_proposal':
      return [
        ...head,
        status('diagnosing', '졸업요건을 진단하는 중'),
        { event: 'result', data: { diagnosis: fakeDiagnosis() } },
        { event: 'citation', data: { items: [CITATION] } },
        NEEDS_CHECK,
        status('writing', '설명을 쓰는 중'),
        ...tokens(LLM_TEXT),
        {
          event: 'memory',
          data: {
            proposals: [{ category: 'fact', key: null, content: 'AI 연구실에 관심이 있음', value: null }],
          },
        },
        done('llm'),
      ];
    case 'normal':
    default: {
      const roadmap = wantsRoadmap(message);
      return [
        ...head,
        status('diagnosing', '졸업요건을 진단하는 중'),
        ...(roadmap ? [status('planning', '학기별 로드맵을 만드는 중')] : []),
        {
          event: 'result',
          data: roadmap
            ? { diagnosis: fakeDiagnosis(), roadmap: fakeRoadmap(ctx.roadmapId) }
            : { diagnosis: fakeDiagnosis() },
        },
        { event: 'citation', data: { items: roadmap ? [CITATION, CITATION_EVAL] : [CITATION] } },
        NEEDS_CHECK,
        status('writing', '설명을 쓰는 중'),
        ...tokens(
          roadmap
            ? '2028년 2학기 졸업을 목표로 학기당 18학점씩 배치했어요. 다음 학기에는 기초필수인 컴퓨터구조개론과 1만라인프로젝트 지정 과목을 먼저 넣었어요. 전공심화 과목은 후보를 눌러 바꿀 수 있어요.'
            : LLM_TEXT,
        ),
        done('llm'),
      ];
    }
  }
}

/** Step 목록을 text/event-stream 응답 본문으로 흘린다. */
export function sseStream(steps: Step[], delay: number): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  let i = 0;
  return new ReadableStream<Uint8Array>({
    async pull(controller) {
      if (i >= steps.length) {
        controller.close();
        return;
      }
      const s = steps[i++];
      const wait = s.wait ?? delay;
      if (wait > 0) await new Promise((r) => setTimeout(r, wait));
      if (i === 1) controller.enqueue(enc.encode(': ping\n\n'));
      controller.enqueue(enc.encode(`event: ${s.event}\ndata: ${JSON.stringify(s.data)}\n\n`));
    },
  });
}
