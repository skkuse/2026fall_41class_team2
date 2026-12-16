// 관리자 페이지 (README 3.11) — M-01~M-17
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { mockConfig } from '@/mocks/config';
import { db, resetMockDb } from '@/mocks/db';
import { fail, hang, renderApp } from '@/test/utils';

describe('RequireAdmin', () => {
  it('운영자가 아니면 403 화면 (화면 권한)', async () => {
    mockConfig.role = 'student';
    resetMockDb();
    renderApp('/admin/metrics');
    expect(await screen.findByText('운영자만 들어갈 수 있어요')).toBeInTheDocument();
    expect(screen.getByText('403')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '관리자' })).not.toBeInTheDocument();
  });

  it('/admin은 신고 탭으로 보낸다', async () => {
    const { router } = renderApp('/admin');
    await waitFor(() => expect(router.state.location.pathname).toBe('/admin/reports'));
  });
});

describe('지표 탭', () => {
  it('로딩: 스켈레톤', async () => {
    hang('get', '/admin/metrics');
    renderApp('/admin/metrics');
    expect(await screen.findByRole('status', { name: '지표 불러오는 중' })).toBeInTheDocument();
  });

  it('오류: 오류 상자', async () => {
    fail('get', '/admin/metrics');
    renderApp('/admin/metrics');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
  });

  it('빈 상태: 계산된 지표가 없으면 안내', async () => {
    db.metrics = { metrics: [], latency: [] };
    renderApp('/admin/metrics');
    expect(await screen.findByText('아직 계산된 지표가 없어요')).toBeInTheDocument();
  });

  it('정상: P95 표, 지표 카드 17개, 미달 지표는 "미달" 배지, 개선 과제 메모 등록 (M-03)', async () => {
    const user = userEvent.setup();
    renderApp('/admin/metrics');
    const p95 = await screen.findByRole('region', { name: '응답 시간 P95' });
    expect(within(p95).getByText('채팅 첫 이벤트')).toBeInTheDocument();
    expect(within(p95).getByText('1.18초')).toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(17);
    const m03 = screen.getByRole('article', { name: 'M-03 주간 완료율' });
    expect(within(m03).getByText('미달')).toBeInTheDocument();
    expect(within(m03).getByText('82%')).toBeInTheDocument();
    expect(
      within(screen.getByRole('article', { name: 'M-01 마감 일시 일치율' })).queryByText('미달'),
    ).not.toBeInTheDocument();
    expect(
      within(screen.getByRole('article', { name: 'M-01 마감 일시 일치율' })).getByText(
        /표본 100 · 평가자 운영자/,
      ),
    ).toBeInTheDocument();
    await user.type(within(m03).getByRole('textbox', { name: 'M-03 개선 과제 메모' }), '마감 알림 문구 개선');
    await user.click(within(m03).getByRole('button', { name: '등록' }));
    expect(await within(m03).findByText('개선 과제: 마감 알림 문구 개선')).toBeInTheDocument();
  });

  it('표본 평가 결과 입력 (M-01)', async () => {
    const user = userEvent.setup();
    renderApp('/admin/metrics');
    const form = await screen.findByRole('region', { name: '표본 평가 결과 입력' });
    await user.type(within(form).getByLabelText('값'), '99');
    await user.type(within(form).getByLabelText('표본 수'), '100');
    await user.type(within(form).getByLabelText('평가자'), '운영자');
    await user.click(within(form).getByRole('button', { name: '입력' }));
    expect(await screen.findByText('표본 평가 결과를 입력했어요')).toBeInTheDocument();
  });
});

describe('오류 신고 탭', () => {
  it('로딩·오류·빈 상태', async () => {
    hang('get', '/admin/reports');
    const a = renderApp('/admin/reports');
    expect(await screen.findByRole('status', { name: '불러오는 중' })).toBeInTheDocument();
    a.unmount();
    fail('get', '/admin/reports');
    const b = renderApp('/admin/reports');
    expect(await screen.findByText('불러오지 못했어요')).toBeInTheDocument();
    b.unmount();
  });

  it('빈 상태', async () => {
    db.adminReports = [];
    renderApp('/admin/reports');
    expect(await screen.findByText('처리할 신고가 없어요')).toBeInTheDocument();
  });

  it('정상: 상세(질문과 답), 원인 선택, 규칙 데이터 오류면 회귀 체크리스트, 처리 (M-17)', async () => {
    const user = userEvent.setup();
    renderApp('/admin/reports');
    const list = await screen.findByRole('list', { name: '신고 목록' });
    expect(within(list).getAllByRole('button')).toHaveLength(3);
    expect(screen.getByText('졸업까지 뭐가 남았어?')).toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: '규칙 데이터 오류' }));
    expect(screen.getByText('회귀 사례로 추가')).toBeInTheDocument();
    await user.type(screen.getByLabelText('처리 메모'), 'YAML 수정');
    await user.click(screen.getByRole('button', { name: '처리 완료' }));
    expect(await screen.findByText('처리했어요')).toBeInTheDocument();
    await waitFor(() =>
      expect(within(screen.getByRole('list', { name: '신고 목록' })).getAllByRole('button')).toHaveLength(2),
    );
  });
});

describe('꼭 알아야 할 것·공고·바로가기 탭', () => {
  it('꼭 알아야 할 것: 현재·예약·지난 목록과 내리기', async () => {
    const user = userEvent.setup();
    renderApp('/admin/must-know');
    const current = await screen.findByRole('region', { name: /현재 노출 중 2건/ });
    await user.click(within(current).getAllByRole('button', { name: '내리기' })[0]);
    expect(await screen.findByRole('region', { name: /현재 노출 중 1건/ })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: /예약 1건/ })).toBeInTheDocument();
  });

  it('공고: 내리기·되살리기', async () => {
    const user = userEvent.setup();
    renderApp('/admin/postings');
    const row = (await screen.findByText('지능형 시스템 연구실 학부연구생 모집')).closest('tr')!;
    await user.click(within(row).getByRole('button', { name: '내리기' }));
    expect(await within(row).findByRole('button', { name: '되살리기' })).toBeInTheDocument();
    expect(db.postings.find((p) => p.posting_id === 701)?.status).toBe('removed');
  });

  it('바로가기: 끊긴 링크 강조, 추가', async () => {
    const user = userEvent.setup();
    renderApp('/admin/links');
    expect(await screen.findByText('끊김')).toBeInTheDocument();
    expect(screen.getByText('끊긴 링크 1개')).toBeInTheDocument();
    await user.type(screen.getByLabelText('새 바로가기 이름'), '장학 안내');
    await user.clear(screen.getByLabelText('새 바로가기 주소'));
    await user.type(screen.getByLabelText('새 바로가기 주소'), 'https://www.skku.edu/scholarship');
    await user.click(screen.getByRole('button', { name: '추가' }));
    expect(await screen.findByText('장학 안내')).toBeInTheDocument();
  });
});
