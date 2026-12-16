// 졸업요건 진단과 역산 로드맵 (README 3.6, 3.7, 8.3) — M-07, M-08, M-10, M-11, M-17
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { setMockScenario } from '@/mocks/config';
import { db } from '@/mocks/db';
import { fail, hang, renderApp, respond } from '@/test/utils';
import { LIMIT_REACHED, PRIVACY_NOTICE } from './ChatPanel';

async function ask(text: string) {
  const user = userEvent.setup();
  const input = await screen.findByRole('textbox', { name: '질문 입력' });
  await user.type(input, text);
  await user.keyboard('{Enter}');
  return user;
}

const chat = () => screen.getByRole('region', { name: '졸업요건 채팅' });
const lastAnswer = () => screen.getAllByTestId('assistant-turn').at(-1)!;

describe('이수 내역 표', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/graduation/meta');
    renderApp('/graduation');
    expect(await screen.findByRole('status', { name: '이수 내역 불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/graduation/meta');
    renderApp('/graduation');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태: 졸업 규정이 없는 입학년도', async () => {
    respond('get', '/graduation/meta', { supported: false, admission_year: 2015 });
    renderApp('/graduation');
    expect(await screen.findByText('아직 2015학번 졸업 규정이 준비되지 않았어요')).toBeInTheDocument();
  });

  it('정상: 과목 표, 실시간 영역 합계, 평가 항목 체크(self_report만), 바뀐 것이 있을 때만 저장', async () => {
    const user = userEvent.setup();
    renderApp('/graduation');
    expect(await screen.findAllByTestId('course-row')).toHaveLength(8);
    const sums = screen.getByRole('region', { name: '영역별 합계' });
    expect(within(sums).getByText('전공코어').closest('tr')).toHaveTextContent('9 / 21');
    expect(screen.getByRole('checkbox', { name: /인턴십 수행했어요/ })).toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: /1만라인프로젝트/ })).not.toBeInTheDocument();
    const save = screen.getByRole('button', { name: '저장' });
    expect(save).toBeDisabled();

    // 과목 코드 자동 완성 → 과목명·학점·영역 채우기 → 합계가 바로 바뀐다
    await user.click(screen.getByRole('button', { name: '과목 추가' }));
    const code = screen.getByRole('combobox', { name: '9번째 과목 코드' });
    await user.type(code, 'SWE3005');
    await user.click(await screen.findByRole('option', { name: /컴퓨터구조개론/ }));
    expect(screen.getByRole('textbox', { name: '9번째 과목명' })).toHaveValue('컴퓨터구조개론');
    expect(within(sums).getByText('전공코어').closest('tr')).toHaveTextContent('12 / 21');
    expect(save).toBeEnabled();
    await user.click(save);
    expect(await screen.findByText('이수 내역을 저장했어요')).toBeInTheDocument();
    expect(db.transcript.records.some((r) => r.course_code === 'SWE3005')).toBe(true);
  });

  it('같은 과목 코드가 두 번 있으면 저장 전에 알려 준다', async () => {
    const user = userEvent.setup();
    renderApp('/graduation');
    await screen.findAllByTestId('course-row');
    await user.click(screen.getByRole('button', { name: '과목 추가' }));
    await user.type(screen.getByRole('combobox', { name: '9번째 과목 코드' }), 'SWE2015');
    await user.type(screen.getByRole('spinbutton', { name: '9번째 학점' }), '3');
    await user.selectOptions(screen.getByRole('combobox', { name: '9번째 인정 영역' }), 'major_core');
    await user.click(screen.getByRole('button', { name: '저장' }));
    expect(await screen.findByText('SWE2015: 같은 과목 코드가 두 번 있어요')).toBeInTheDocument();
  });
});

describe('졸업요건 채팅', () => {
  it('개인정보 안내, 남은 질문 수, 지난 대화를 보여준다', async () => {
    renderApp('/graduation');
    expect(await screen.findByText(PRIVACY_NOTICE)).toBeInTheDocument();
    expect(screen.getByLabelText('오늘 남은 질문')).toHaveTextContent('17/20');
    expect(await within(chat()).findByText('졸업까지 뭐가 남았어?')).toBeInTheDocument();
  });

  it('처음이면 제안 질문 칩', async () => {
    db.history = [];
    renderApp('/graduation');
    expect(await screen.findByRole('button', { name: '2030년 1학기에 졸업하려면?' })).toBeInTheDocument();
  });

  it('normal: 진단 표, 근거 조항 칩, 확인 필요, 설명 글, 남은 질문 수 갱신 (M-07, M-08)', async () => {
    db.history = [];
    renderApp('/graduation');
    await ask('졸업까지 뭐가 남았어?');
    await waitFor(() => expect(screen.getByLabelText('오늘 남은 질문')).toHaveTextContent('16/20'));
    const a = lastAnswer();
    expect(within(a).getByRole('region', { name: '진단 결과' })).toHaveTextContent('전공코어');
    expect(within(a).getByText('미이수')).toBeInTheDocument();
    expect(within(a).getByRole('link', { name: /전공학점 이수기준표/ })).toHaveAttribute('target', '_blank');
    expect(within(a).getByText('직접 확인이 필요한 항목')).toBeInTheDocument();
    expect(within(a).getByText(/전공코어가 9학점/)).toBeInTheDocument();
    expect(within(a).getByRole('button', { name: '오류 신고' })).toBeInTheDocument();
  });

  it('normal(로드맵): 학기별 타임라인, 슬롯 칩, 후보 교체 → 다시 검증 (M-10, M-11)', async () => {
    db.history = [];
    const user = userEvent.setup();
    renderApp('/graduation');
    await ask('2028년 2학기에 졸업하려면?');
    const roadmap = await within(chat()).findByRole('region', { name: '학기별 로드맵' });
    expect(within(roadmap).getByText('2027년 1학기')).toBeInTheDocument();
    expect(within(roadmap).getByText('교양-글로벌')).toBeInTheDocument();
    await user.click(within(roadmap).getAllByRole('button', { name: /후보/ })[0]);
    await user.click(within(roadmap).getByRole('button', { name: /SWE3011/ }));
    await waitFor(() => expect(within(roadmap).queryByRole('alert')?.textContent ?? '').toBe(''));
    expect(await within(roadmap).findByText('다시 검증했어요(위반 0건)')).toBeInTheDocument();
    expect(within(roadmap).getByText('정보보호개론')).toBeInTheDocument();
  });

  it('로드맵 후보 교체가 검증을 통과하지 못하면 위반 조건을 보여준다 (M-10)', async () => {
    db.history = [];
    const user = userEvent.setup();
    renderApp('/graduation');
    await ask('2028년 2학기에 졸업하려면?');
    const roadmap = await within(chat()).findByRole('region', { name: '학기별 로드맵' });
    await user.click(within(roadmap).getAllByRole('button', { name: /후보/ })[0]);
    await user.click(within(roadmap).getByRole('button', { name: /SWE3033/ }));
    const alert = await within(roadmap).findByRole('alert');
    expect(alert).toHaveTextContent('중복 과목');
  });

  it('missing_target: 질문과 학기 빠른 입력 칩 (빠진 정보 먼저 묻기)', async () => {
    db.history = [];
    setMockScenario('missing_target');
    renderApp('/graduation');
    await ask('다음 학기에 뭐 들어?');
    expect(
      await within(chat()).findByText('목표 졸업 학기를 알려 주세요. 예: 2030년 1학기'),
    ).toBeInTheDocument();
    expect(within(chat()).getByRole('button', { name: '2030년 1학기' })).toBeInTheDocument();
    expect(within(chat()).queryByRole('region', { name: '진단 결과' })).not.toBeInTheDocument();
  });

  it('infeasible: 가장 빠른 졸업 학기와 빠른 응답 칩', async () => {
    db.history = [];
    setMockScenario('infeasible');
    renderApp('/graduation');
    await ask('2029년 2학기에 졸업하려면?');
    const box = await within(chat()).findByRole('region', { name: '졸업 불가 조건' });
    expect(box).toHaveTextContent('가장 빠른 졸업 학기: 2030년 1학기');
    expect(within(box).getByRole('button', { name: '목표를 2030-1로' })).toBeInTheDocument();
    expect(within(box).getByRole('button', { name: '학기당 학점 늘리기' })).toBeInTheDocument();
  });

  it('claim_match_conflict: 정정 결과와 자동 신고 안내', async () => {
    db.history = [];
    setMockScenario('claim_match_conflict');
    renderApp('/graduation');
    await ask('SWE2010은 글로벌로 들었어');
    const claim = await within(chat()).findByRole('region', { name: '과목 정정 결과' });
    expect(claim).toHaveTextContent('운영자에게 자동으로 알렸어요');
  });

  it('claim_mismatch: 진단은 그대로 두고 조항을 보여준다', async () => {
    db.history = [];
    setMockScenario('claim_mismatch');
    renderApp('/graduation');
    await ask('SWE2010은 글로벌로 들었어');
    expect(await within(chat()).findByRole('region', { name: '과목 정정 결과' })).toHaveTextContent(
      '진단은 그대로 둡니다',
    );
  });

  it('llm_down: 글을 code_text로 바꾸고 작은 안내를 붙인다', async () => {
    db.history = [];
    setMockScenario('llm_down');
    renderApp('/graduation');
    await ask('졸업까지 뭐가 남았어?');
    expect(await within(chat()).findByText('간단한 결과 글로 보여드렸어요')).toBeInTheDocument();
    const a = lastAnswer();
    expect(a).toHaveTextContent('전공코어 9학점, 글로벌 3학점입니다');
    expect(a).not.toHaveTextContent('전공코어가 12학점');
  });

  it('memory_proposal: "기억했어요" 칩', async () => {
    db.history = [];
    setMockScenario('memory_proposal');
    renderApp('/graduation');
    await ask('AI 연구실에 가 보고 싶어');
    expect(await within(chat()).findByText('기억했어요: AI 연구실에 관심이 있음')).toBeInTheDocument();
  });

  it('timeout: 받은 결과는 남기고 늦어짐 안내', async () => {
    db.history = [];
    setMockScenario('timeout');
    renderApp('/graduation');
    await ask('졸업까지 뭐가 남았어?');
    expect(await within(chat()).findByText(/응답이 늦어지고 있어요/)).toBeInTheDocument();
    expect(within(lastAnswer()).getByRole('region', { name: '진단 결과' })).toBeInTheDocument();
  });

  it('스트림 중 error: 받은 글을 남기고 "잠시 후 다시 시도해 주세요"', async () => {
    db.history = [];
    setMockScenario('error_midstream');
    renderApp('/graduation');
    await ask('졸업까지 뭐가 남았어?');
    const alert = await within(chat()).findByRole('alert');
    expect(alert).toHaveTextContent('잠시 후 다시 시도해 주세요');
    expect(lastAnswer()).toHaveTextContent('2024학번 기준으로');
  });

  it('스트림 전 오류(429): 입력창을 막고 안내 (M-17과 무관한 하루 제한)', async () => {
    db.history = [];
    db.me.chat_remaining_today = 1;
    fail('post', '/graduation/chat', 429, 'chat_limit_exceeded', '오늘 질문을 모두 썼어요.');
    renderApp('/graduation');
    await ask('졸업까지 뭐가 남았어?');
    expect(await within(chat()).findAllByText(LIMIT_REACHED)).not.toHaveLength(0);
    expect(within(chat()).queryByRole('textbox', { name: '질문 입력' })).not.toBeInTheDocument();
  });

  it('남은 질문이 0이면 처음부터 입력창을 막는다', async () => {
    db.me.chat_remaining_today = 0;
    renderApp('/graduation');
    expect(
      await within(await screen.findByRole('region', { name: '졸업요건 채팅' })).findByText(LIMIT_REACHED),
    ).toBeInTheDocument();
  });

  it('500자를 넘으면 전송을 막고 남은 글자를 coral로 보여준다', async () => {
    const user = userEvent.setup();
    renderApp('/graduation');
    const input = await screen.findByRole('textbox', { name: '질문 입력' });
    await user.click(input);
    await user.paste('가'.repeat(501));
    expect(screen.getByText(/1자 넘음/)).toBeInTheDocument();
    expect(within(chat()).getByRole('button', { name: '전송' })).toBeDisabled();
  });

  it('오류 신고 → 내 신고 목록 (M-17)', async () => {
    const user = userEvent.setup();
    renderApp('/graduation');
    await user.click(
      (
        await within(await screen.findByRole('region', { name: '졸업요건 채팅' })).findAllByRole('button', {
          name: '오류 신고',
        })
      )[0],
    );
    await user.type(screen.getByLabelText('무엇이 틀렸나요?'), '글로벌 학점이 틀렸어요');
    await user.click(screen.getByRole('button', { name: '신고' }));
    expect(await screen.findByText(/신고했어요/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: '내 신고' }));
    const dialog = await screen.findByRole('dialog', { name: '내 신고' });
    expect(await within(dialog).findByText('글로벌 학점이 틀렸어요')).toBeInTheDocument();
    expect(within(dialog).getByText('학과 개별 승인')).toBeInTheDocument();
  });
});
