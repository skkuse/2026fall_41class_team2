// 가입: 개인정보 동의 + 가입 질문 (README 3.1-3~5) — M-14
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

async function toQuestions() {
  const user = userEvent.setup();
  const next = await screen.findByRole('button', { name: '다음' });
  expect(next).toBeDisabled();
  await user.click(screen.getByLabelText('모두 확인했고 동의합니다'));
  await user.click(next);
  return user;
}

describe('OnboardingPage', () => {
  it('가입 전 사용자는 /onboarding으로 보내고, 동의하지 않으면 다음으로 갈 수 없다', async () => {
    db.me.onboarded = false;
    const { router } = renderApp('/');
    expect(await screen.findByRole('heading', { name: '개인정보 수집·이용 동의' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/onboarding');
    expect(screen.getByRole('note', { name: 'LLM 처리 안내' })).toHaveTextContent('최대 30일');
    expect(screen.getByRole('button', { name: '다음' })).toBeDisabled();
  });

  it('로딩: 관심 분야를 불러오는 동안 스켈레톤', async () => {
    db.me.onboarded = false;
    hang('get', '/meta/interests');
    renderApp('/onboarding');
    await toQuestions();
    expect(await screen.findByRole('status', { name: '관심 분야 불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 관심 분야를 못 불러오면 오류 상자', async () => {
    db.me.onboarded = false;
    fail('get', '/meta/interests');
    renderApp('/onboarding');
    await toQuestions();
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('정상: 학번·관심 분야를 넣고 등록하면 "가입되었습니다" 뒤 홈으로', async () => {
    db.me.onboarded = false;
    const { router } = renderApp('/onboarding');
    const user = await toQuestions();
    const register = screen.getByRole('button', { name: '등록' });
    expect(register).toBeDisabled();
    await user.type(screen.getByLabelText('학번'), '2026123456');
    expect(screen.getByText('2026학번')).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'AI·머신러닝' }));
    await user.click(screen.getByRole('button', { name: '보안' }));
    await user.click(register);
    expect(await screen.findByText('가입되었습니다')).toBeInTheDocument();
    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    expect(db.me.student_no).toBe('2026123456');
  });

  it('관심 분야는 5개까지만 고를 수 있다', async () => {
    db.me.onboarded = false;
    renderApp('/onboarding');
    const user = await toQuestions();
    for (const name of ['AI·머신러닝', '보안', '창업', '봉사·교류', '웹·앱 개발'])
      await user.click(await screen.findByRole('button', { name }));
    expect(screen.getByRole('button', { name: '게임·그래픽스' })).toBeDisabled();
  });
});
