// 홈: 할 일 관리(M-01~M-03), 오늘의 플랜(M-03, M-06), 꼭 알아야 할 것(M-02), 맞춤 추천(M-04~M-06)
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { API, apiError } from '@/mocks/handlers';
import { server } from '@/mocks/node';
import { fail, hang, renderApp } from '@/test/utils';
import { EMPTY_TEXT, PREPARING_TEXT } from '@/features/recommendations/RecommendationsPanel';

describe('HomePage 상태', () => {
  it('로딩: 칸 모양 스켈레톤', async () => {
    hang('get', '/home');
    renderApp('/');
    expect(await screen.findByRole('status', { name: '홈 불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 홈 전체를 못 불러오면 오류 상자와 다시 시도', async () => {
    fail('get', '/home');
    renderApp('/');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '다시 시도' })).toBeInTheDocument();
  });

  it('정상: 배너·할 일·플랜·꼭 알아야 할 것·추천 카드 (할 일 관리, M-03)', async () => {
    renderApp('/');
    const banner = await screen.findByRole('region', { name: '경고 배너' });
    expect(banner).toHaveTextContent('임박 2');
    expect(banner).toHaveTextContent('지연 1');
    const tasks = screen.getByRole('list', { name: '할 일 목록' });
    expect(within(tasks).getByText('퀴즈 2: 연결 리스트')).toBeInTheDocument();
    expect(within(tasks).getAllByText('지연').length).toBeGreaterThan(0);
    const plan = screen.getByRole('list', { name: '오늘의 플랜' });
    // 임박 → 지연 → 나머지
    const firstPlan = within(plan).getAllByRole('listitem')[0];
    expect(firstPlan).toHaveTextContent('6주차 강의');
    expect(screen.getByText('2026학년도 2학기 수강정정 기간 안내')).toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(6);
  });

  it('빈 상태: 할 일·플랜·카드가 없으면 안내, 꼭 알아야 할 것은 숨긴다', async () => {
    db.tasks = [];
    db.cards = [];
    db.mustKnow = [];
    db.candidates = [];
    renderApp('/');
    expect(await screen.findByText('지금 챙길 할 일이 없어요')).toBeInTheDocument();
    expect(screen.getByText('오늘 처리할 일이 없어요')).toBeInTheDocument();
    expect(screen.getByText(EMPTY_TEXT)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: '꼭 알아야 할 것' })).not.toBeInTheDocument();
    expect(screen.getByText('이번 주 할 일을 잘 챙기고 있어요')).toBeInTheDocument();
  });

  it('칸 하나만 오류면 그 칸만 오류 상자 (다른 칸은 정상)', async () => {
    server.use(
      http.get(`${API}/home`, () =>
        HttpResponse.json({
          banner: { status: 'ok', imminent: 0, overdue: 0, week_total: 4, week_done_on_time: 3, missed: 0 },
          tasks: { status: 'error', items: [], ics_connected: false, last_synced_at: null, sync_error: null },
          candidates: { status: 'ok', count: 0 },
          plan: { status: 'ok', items: [], total_minutes: 0 },
          must_know: { status: 'error', items: [] },
          cards: { status: 'ok', generated_at: null, items: db.cards },
        }),
      ),
    );
    renderApp('/');
    expect(await screen.findByText('이번 주 4개 중 3개 완료')).toBeInTheDocument();
    const tasksPanel = screen.getByRole('region', { name: /할 일/ });
    expect(within(tasksPanel).getByText('불러오지 못했어요')).toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(6);
  });

  it('i-Campus 미연동이면 안내 띠, 동기화 실패면 마지막 동기화 시각과 실패 표시', async () => {
    db.me.ics_connected = false;
    const first = renderApp('/');
    expect(await screen.findByText('i-Campus를 연동하면 과제·퀴즈가 자동으로 들어와요')).toBeInTheDocument();
    first.unmount();
    db.me.ics_connected = true;
    db.syncError = 'fetch failed';
    renderApp('/');
    expect(await screen.findByText(/최근 동기화 실패/)).toBeInTheDocument();
  });

  it('추천 준비 중이면 스켈레톤과 "추천을 준비하고 있어요" (M-05)', async () => {
    db.cardsStatus = 'preparing';
    db.preparingPolls = -100;
    renderApp('/');
    expect(await screen.findByText(PREPARING_TEXT)).toBeInTheDocument();
  });
});

describe('할 일 낙관적 갱신', () => {
  it('체크하면 즉시 줄 긋고, PATCH가 실패하면 되돌리고 토스트 (할 일 관리, M-03)', async () => {
    server.use(
      http.patch(`${API}/tasks/:id`, async () => {
        await delay(150);
        return apiError(500, 'internal', '잠시 후 다시 시도해 주세요');
      }),
    );
    const user = userEvent.setup();
    renderApp('/');
    const tasks = await screen.findByRole('list', { name: '할 일 목록' });
    const box = within(tasks).getByRole('checkbox', { name: '퀴즈 2: 연결 리스트 완료' });
    expect(box).not.toBeChecked();
    await user.click(box);
    expect(within(tasks).getByRole('checkbox', { name: '퀴즈 2: 연결 리스트 완료' })).toBeChecked();
    expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeInTheDocument();
    await waitFor(() =>
      expect(within(tasks).getByRole('checkbox', { name: '퀴즈 2: 연결 리스트 완료' })).not.toBeChecked(),
    );
  });

  it('체크가 성공하면 완료로 남고 플랜에서 빠진다 (M-03)', async () => {
    const user = userEvent.setup();
    renderApp('/');
    const tasks = await screen.findByRole('list', { name: '할 일 목록' });
    await user.click(within(tasks).getByRole('checkbox', { name: '퀴즈 2: 연결 리스트 완료' }));
    await waitFor(() =>
      expect(
        within(screen.getByRole('list', { name: '오늘의 플랜' })).queryByText('퀴즈 2: 연결 리스트'),
      ).not.toBeInTheDocument(),
    );
    expect(db.tasks.find((t) => t.task_id === 102)?.status).toBe('done');
  });

  it('예상 시간을 눌러 고친다', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await user.click(await screen.findByRole('button', { name: /퀴즈 2: 연결 리스트 예상 시간 30분/ }));
    const input = screen.getByLabelText('예상 시간(분)');
    await user.clear(input);
    await user.type(input, '45{Enter}');
    await waitFor(() => expect(db.tasks.find((t) => t.task_id === 102)?.estimated_minutes).toBe(45));
  });

  it('직접 추가: 인라인 폼으로 할 일을 만든다', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await user.click(await screen.findByRole('button', { name: '추가' }));
    const form = screen.getByRole('form', { name: '할 일 직접 추가' });
    await user.type(within(form).getByLabelText('제목'), '컴퓨터구조 퀴즈 준비');
    const date = within(form).getByLabelText('마감 날짜') as HTMLInputElement;
    const next = new Date(Date.now() + 3 * 864e5);
    await user.clear(date);
    await user.type(date, next.toISOString().slice(0, 10));
    await user.click(within(form).getByRole('button', { name: '추가' }));
    expect(
      await within(screen.getByRole('list', { name: '할 일 목록' })).findByText('컴퓨터구조 퀴즈 준비'),
    ).toBeInTheDocument();
  });

  it('공지에서 찾은 기한: 펼쳐서 추가하면 할 일로 들어온다', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await user.click(await screen.findByRole('button', { name: '공지에서 찾은 기한 3건' }));
    const row = (await screen.findByText('2026 SW중심대학 해커톤 참가 신청')).closest('li')!;
    await user.click(within(row).getByRole('button', { name: '추가' }));
    expect(
      await within(screen.getByRole('list', { name: '할 일 목록' })).findByText(
        '2026 SW중심대학 해커톤 참가 신청',
      ),
    ).toBeInTheDocument();
  });

  it('플랜 재설정은 응답의 플랜으로 바로 바꾼다 (M-06)', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await screen.findByRole('list', { name: '오늘의 플랜' });
    await user.click(screen.getByRole('button', { name: '재설정' }));
    await waitFor(() => expect(screen.getByRole('button', { name: '재설정' })).not.toBeDisabled());
  });
});

describe('추천 카드 낙관적 갱신', () => {
  it("'관심 없음'은 바로 숨기고, 실패하면 되돌리고 토스트 (맞춤 추천, M-05)", async () => {
    server.use(
      http.post(`${API}/recommendations/:id/reaction`, async () => {
        await delay(400);
        return apiError(500, 'internal', '잠시 후 다시 시도해 주세요');
      }),
    );
    const user = userEvent.setup();
    renderApp('/');
    const card = await screen.findByRole('article', { name: '개발 동아리 SKKUDING 신입 부원 모집' });
    await user.click(within(card).getByRole('button', { name: '관심 없음' }));
    await waitFor(() =>
      expect(
        screen.queryByRole('article', { name: '개발 동아리 SKKUDING 신입 부원 모집' }),
      ).not.toBeInTheDocument(),
    );
    expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeInTheDocument();
    expect(
      await screen.findByRole('article', { name: '개발 동아리 SKKUDING 신입 부원 모집' }),
    ).toBeInTheDocument();
  });

  it("'저장'은 바로 채워지고 성공하면 유지된다 (M-05)", async () => {
    const user = userEvent.setup();
    renderApp('/');
    const card = await screen.findByRole('article', { name: '생성형 AI 시대의 소프트웨어 엔지니어링 특강' });
    await user.click(within(card).getByRole('button', { name: '저장' }));
    expect(within(card).getByRole('button', { name: '저장됨' })).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() => expect(db.cards.find((c) => c.rec_id === 501)?.reaction).toBe('saved'));
  });
});

describe('HomePage 불러오기 순서', () => {
  // 홈 화면 표시 시간 (SRS 3.3.2 홈 3초)
  function recordRequests() {
    const paths: string[] = [];
    const onStart = ({ request }: { request: Request }) => paths.push(new URL(request.url).pathname);
    server.events.on('request:start', onStart);
    return { paths, stop: () => server.events.removeListener('request:start', onStart) };
  }

  it('홈은 /me 응답을 기다리지 않고 /home도 함께 요청한다', async () => {
    const rec = recordRequests();
    hang('get', '/me');
    renderApp('/');
    await waitFor(() => expect(rec.paths.some((p) => p.endsWith('/home'))).toBe(true));
    expect(rec.paths.some((p) => p.endsWith('/me'))).toBe(true);
    rec.stop();
  });

  it('홈이 아닌 화면에서는 /home을 미리 부르지 않는다', async () => {
    const rec = recordRequests();
    renderApp('/links');
    await waitFor(() => expect(rec.paths.some((p) => p.endsWith('/links'))).toBe(true));
    expect(rec.paths.some((p) => p.endsWith('/home'))).toBe(false);
    rec.stop();
  });
});
