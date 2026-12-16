// 내 기억 (README 3.10), 탈퇴 (3.1-9)
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

describe('MemoryPage', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/memory');
    renderApp('/memory');
    expect((await screen.findAllByRole('status', { name: '불러오는 중' })).length).toBeGreaterThan(0);
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/memory');
    renderApp('/memory');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태: 종류마다 "아직 기억한 것이 없어요"', async () => {
    db.memory = [];
    renderApp('/memory');
    expect(await screen.findAllByText('아직 기억한 것이 없어요.')).toHaveLength(5);
  });

  it('정상: 종류별 묶음, 출처 배지, 학번은 지우기 없음, 이수 내역 링크', async () => {
    renderApp('/memory');
    const academic = await screen.findByRole('region', { name: '학번·이수 정보' });
    expect(within(academic).getByText('2024123456')).toBeInTheDocument();
    expect(within(academic).getByRole('button', { name: '학번 고치기' })).toBeInTheDocument();
    expect(within(academic).queryByRole('button', { name: '학번 지우기' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /이수 내역 8과목·.*졸업요건 화면에서 고치기/ })).toHaveAttribute(
      'href',
      '/graduation',
    );
    expect(
      within(screen.getByRole('region', { name: '대화 사실' })).getByText('졸업요건 대화'),
    ).toBeInTheDocument();
  });

  it('고치기: 구조화 키는 value로 보낸다(학번)', async () => {
    const user = userEvent.setup();
    renderApp('/memory');
    await user.click(await screen.findByRole('button', { name: '학번 고치기' }));
    const input = screen.getByRole('textbox', { name: '학번' });
    await user.clear(input);
    await user.type(input, '2025123456');
    await user.click(screen.getByRole('button', { name: '저장' }));
    await waitFor(() => expect(db.me.admission_year).toBe(2025));
    expect(db.memory.find((m) => m.key === 'student_no')?.source).toBe('user_edit');
  });

  it('지우기: 확인 뒤 지운다', async () => {
    const user = userEvent.setup();
    renderApp('/memory');
    await user.click(await screen.findByRole('button', { name: 'AI 연구실에 가 보고 싶어 함 지우기' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: '지우기' }));
    await waitFor(() => expect(screen.queryByText('AI 연구실에 가 보고 싶어 함')).not.toBeInTheDocument());
  });

  it('탈퇴: 이메일을 다시 입력해야 진행하고, 끝나면 로그인 화면으로', async () => {
    const user = userEvent.setup();
    const { router } = renderApp('/memory');
    await user.click(await screen.findByRole('button', { name: '탈퇴' }));
    const dialog = screen.getByRole('dialog');
    const confirm = within(dialog).getByRole('button', { name: '탈퇴' });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/이메일/), 'wrong@g.skku.edu');
    expect(confirm).toBeDisabled();
    await user.clear(within(dialog).getByLabelText(/이메일/));
    await user.type(within(dialog).getByLabelText(/이메일/), 'student@g.skku.edu');
    await user.click(confirm);
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
  });
});
