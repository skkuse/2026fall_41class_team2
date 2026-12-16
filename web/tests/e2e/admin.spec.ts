// E2E: 관리 — 3.11, M-01~M-17 (운영자: ADMIN_EMAILS에 admin-e2e@g.skku.edu)
import { expect, test } from '@playwright/test';
import { ADMIN_EMAIL, loginOrSignUp, signUpNewStudent } from './helpers';

test('학생은 관리자 화면에 들어갈 수 없다(403)', async ({ page }) => {
  await signUpNewStudent(page);
  await expect(
    page.getByRole('navigation', { name: '주 메뉴' }).getByRole('link', { name: '관리자' }),
  ).toHaveCount(0);
  await page.goto('/admin/metrics');
  await expect(page.getByText('운영자만 들어갈 수 있어요')).toBeVisible();
});

test('운영자: 다섯 탭, 지표(P95·목표선), 바로가기 추가·지우기, 꼭 알아야 할 것', async ({ page }) => {
  await loginOrSignUp(page, ADMIN_EMAIL);
  await page.getByRole('navigation', { name: '주 메뉴' }).getByRole('link', { name: '관리자' }).click();
  await expect(page).toHaveURL(/\/admin\/reports$/);
  await expect(page.getByRole('tab', { name: '열림' })).toBeVisible();

  // 지표
  await page.getByRole('navigation', { name: '관리자 탭' }).getByRole('link', { name: '지표' }).click();
  await expect(page.getByRole('heading', { name: '응답 시간 P95' })).toBeVisible();
  await expect(
    page.getByRole('article').first().or(page.getByText('아직 계산된 지표가 없어요')),
  ).toBeVisible();

  // 바로가기
  await page.getByRole('navigation', { name: '관리자 탭' }).getByRole('link', { name: '바로가기' }).click();
  const name = `E2E 링크 ${Date.now()}`.slice(0, 40);
  await page.getByLabel('새 바로가기 이름').fill(name);
  await page.getByLabel('새 바로가기 주소').fill('https://www.skku.edu/e2e');
  await page.getByRole('button', { name: '추가', exact: true }).click();
  const row = page.getByTestId('admin-link-row').filter({ hasText: name });
  await expect(row).toBeVisible();
  await row.getByRole('button', { name: `${name} 지우기` }).click();
  await page.getByRole('dialog').getByRole('button', { name: '지우기' }).click();
  await expect(row).toHaveCount(0);

  // 꼭 알아야 할 것 / 공고
  await page
    .getByRole('navigation', { name: '관리자 탭' })
    .getByRole('link', { name: '꼭 알아야 할 것' })
    .click();
  await expect(page.getByRole('heading', { name: /현재 노출 중/ })).toBeVisible();
  await page.getByRole('navigation', { name: '관리자 탭' }).getByRole('link', { name: '공고' }).click();
  await expect(
    page.getByRole('heading', { name: /수집된 공고/ }).or(page.getByText('수집된 공고가 없어요')),
  ).toBeVisible();
});
