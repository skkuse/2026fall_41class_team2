// 인턴십·연구실 공고 (README 3.8)
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

describe('PostingsPage', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/postings');
    renderApp('/postings');
    expect(await screen.findByRole('status', { name: '불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/postings');
    renderApp('/postings');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태: 모집 중인 공고가 없으면 안내', async () => {
    db.postings = [];
    renderApp('/postings');
    expect(await screen.findByText('지금 모집 중인 공고가 없어요')).toBeInTheDocument();
  });

  it('정상: 마감 임박순, 마감 없는 공고는 뒤로, 분류 탭', async () => {
    const user = userEvent.setup();
    renderApp('/postings');
    const cards = await screen.findAllByRole('article');
    expect(cards[0]).toHaveAccessibleName('2027 동계 학과 인턴십(교내 연구실) 참여자 모집');
    expect(within(cards[0]).getByText(/D-1/)).toBeInTheDocument();
    expect(within(cards.at(-1)!).getByText('마감일 없음')).toBeInTheDocument();
    expect(within(cards.at(-1)!).getByRole('button', { name: '할 일에 넣기' })).toBeDisabled();
    await user.click(screen.getByRole('tab', { name: 'TA' }));
    await waitFor(() => expect(screen.getAllByRole('article')).toHaveLength(1));
  });

  it('할 일에 넣기: 처음엔 추가, 두 번째는 "이미 할 일에 있어요"', async () => {
    const user = userEvent.setup();
    renderApp('/postings');
    const card = await screen.findByRole('article', { name: '2027-1 자료구조개론 TA 모집' });
    await user.click(within(card).getByRole('button', { name: '할 일에 넣기' }));
    expect(await screen.findByText('할 일에 추가되었습니다')).toBeInTheDocument();
    await user.click(within(card).getByRole('button', { name: '할 일에 넣기' }));
    expect(await screen.findByText('이미 할 일에 있어요')).toBeInTheDocument();
  });
});
