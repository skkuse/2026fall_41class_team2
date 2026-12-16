// 로그인·가입 (README 3.1) — M-14, M-15
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { renderApp } from '@/test/utils';
import { CODE_ERROR, DOMAIN_ERROR } from './LoginPage';

describe('LoginPage', () => {
  it('로그인하지 않으면 /login으로 보낸다', async () => {
    const { router } = renderApp('/', { signedIn: false });
    expect(await screen.findByRole('heading', { name: '학교 이메일로 시작하기' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/login');
  });

  it('학교 도메인이 아니면 코드를 보내기 전에 거부한다', async () => {
    const user = userEvent.setup();
    renderApp('/login', { signedIn: false });
    await user.type(await screen.findByLabelText('학교 이메일'), 'someone@gmail.com');
    await user.click(screen.getByRole('button', { name: '인증 코드 받기' }));
    expect(await screen.findByText(DOMAIN_ERROR)).toBeInTheDocument();
    expect(screen.queryByLabelText('인증 코드 1번째 자리')).not.toBeInTheDocument();
  });

  it('틀린 코드는 안내를 보여준다', async () => {
    const user = userEvent.setup();
    renderApp('/login', { signedIn: false });
    await user.type(await screen.findByLabelText('학교 이메일'), 'student@g.skku.edu');
    await user.click(screen.getByRole('button', { name: '인증 코드 받기' }));
    await user.type(await screen.findByLabelText('인증 코드 1번째 자리'), '000000');
    expect(await screen.findByText(CODE_ERROR)).toBeInTheDocument();
  });

  it('코드가 맞고 가입 전이면 /onboarding으로 간다 (붙여넣기 지원)', async () => {
    db.me.onboarded = false;
    const user = userEvent.setup();
    const { router } = renderApp('/login', { signedIn: false });
    await user.type(await screen.findByLabelText('학교 이메일'), 'new@skku.edu');
    await user.click(screen.getByRole('button', { name: '인증 코드 받기' }));
    const first = await screen.findByLabelText('인증 코드 1번째 자리');
    await user.click(first);
    await user.paste('123456');
    await waitFor(() => expect(router.state.location.pathname).toBe('/onboarding'));
  });

  it('가입한 사용자는 코드 확인 뒤 홈으로 간다', async () => {
    const user = userEvent.setup();
    const { router } = renderApp('/login', { signedIn: false });
    await user.type(await screen.findByLabelText('학교 이메일'), 'student@g.skku.edu');
    await user.click(screen.getByRole('button', { name: '인증 코드 받기' }));
    await user.type(await screen.findByLabelText('인증 코드 1번째 자리'), '654321');
    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
  });

  it('세션이 만료되어 돌아오면 안내를 보여준다', async () => {
    renderApp('/login?expired=1', { signedIn: false });
    expect(await screen.findByText(/오랫동안 쓰지 않아 로그아웃되었어요/)).toBeInTheDocument();
  });
});
