// 학교 소식 (README 3.4) — M-12, M-13
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

describe('NewsPage', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/notices');
    renderApp('/news/school');
    expect(await screen.findByRole('status', { name: '불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/notices');
    renderApp('/news/school');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태: 소식이 없으면 안내', async () => {
    db.notices = [];
    renderApp('/news/club');
    expect(await screen.findByText('아직 올라온 소식이 없어요')).toBeInTheDocument();
  });

  it('정상: 최신순 20개, 행 전체가 새 탭 원문 링크, 더 보기 (M-12)', async () => {
    const user = userEvent.setup();
    renderApp('/news/school');
    const links = await screen.findAllByRole('link', { name: /수강정정|계절학기|학생증|리더십|도서관/ });
    expect(links).toHaveLength(20);
    expect(links[0]).toHaveAttribute('target', '_blank');
    expect(links[0]).toHaveAttribute('rel', 'noopener noreferrer');
    await user.click(screen.getByRole('button', { name: '더 보기' }));
    await waitFor(() =>
      expect(screen.getAllByRole('link', { name: /수강정정|계절학기|학생증|리더십|도서관/ })).toHaveLength(
        25,
      ),
    );
    expect(screen.queryByRole('button', { name: '더 보기' })).not.toBeInTheDocument();
  });

  it('검색: 제목·요약 부분 일치 (M-13)', async () => {
    const user = userEvent.setup();
    renderApp('/news/scholarship');
    await screen.findByText('교내 근로장학생(SW융합대학 행정실) 모집');
    await user.type(screen.getByRole('searchbox', { name: '소식 검색' }), '국가장학금');
    await waitFor(() =>
      expect(screen.queryByText('교내 근로장학생(SW융합대학 행정실) 모집')).not.toBeInTheDocument(),
    );
    expect(screen.getByText('2026학년도 2학기 국가장학금 2차 신청')).toBeInTheDocument();
  });
});
