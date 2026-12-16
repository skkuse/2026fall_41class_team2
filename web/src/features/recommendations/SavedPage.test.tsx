// 저장한 카드 (README 3.5-6) — M-04, M-05
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

describe('SavedPage', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/recommendations');
    renderApp('/saved');
    expect(await screen.findByRole('status', { name: '불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/recommendations');
    renderApp('/saved');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태', async () => {
    db.cards.forEach((c) => (c.reaction = null));
    db.savedExtra = [];
    renderApp('/saved');
    expect(await screen.findByText('저장한 카드가 없어요')).toBeInTheDocument();
  });

  it("정상: 끝난 행사는 '종료' 배지, 저장 취소하면 사라진다 (M-04)", async () => {
    const user = userEvent.setup();
    renderApp('/saved');
    const ended = await screen.findByRole('article', { name: '2026 가을 진로 박람회' });
    expect(within(ended).getByText('종료')).toBeInTheDocument();
    const live = screen.getByRole('article', { name: '2026 SW중심대학 해커톤' });
    await user.click(within(live).getByRole('button', { name: '저장 취소' }));
    await waitFor(() =>
      expect(screen.queryByRole('article', { name: '2026 SW중심대학 해커톤' })).not.toBeInTheDocument(),
    );
  });
});
