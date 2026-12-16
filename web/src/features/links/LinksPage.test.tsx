// 바로가기 (README 3.9) — M-16
import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { db } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

describe('LinksPage', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/links');
    renderApp('/links');
    expect(await screen.findByRole('status', { name: '불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/links');
    renderApp('/links');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태', async () => {
    db.links = [];
    renderApp('/links');
    expect(await screen.findByText('등록된 바로가기가 없어요')).toBeInTheDocument();
  });

  it('정상: 끊긴 링크는 학생 화면에서 숨기고 도메인을 보여준다 (M-16)', async () => {
    renderApp('/links');
    const link = await screen.findByRole('link', { name: /i-Campus/ });
    expect(link).toHaveAttribute('href', 'https://canvas.skku.edu');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByText('canvas.skku.edu')).toBeInTheDocument();
    expect(screen.queryByText('옛 학과 게시판')).not.toBeInTheDocument();
  });
});
