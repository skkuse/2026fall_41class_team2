// E2E: 로그인·로그아웃 — 로그인·가입 3.1, M-14, M-15
import { expect, test } from '@playwright/test';
import { login, logout, signUpNewStudent } from './helpers';

test('로그아웃하면 /login으로, 다시 로그인하면 바로 홈', async ({ page }) => {
  const email = await signUpNewStudent(page);
  await logout(page);
  await expect(page.getByRole('heading', { name: '학교 이메일로 시작하기' })).toBeVisible();

  // 로그아웃 뒤에는 어떤 화면도 보이지 않는다
  await page.goto('/memory');
  await expect(page).toHaveURL(/\/login/);

  await login(page, email);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { name: '홈', level: 1 })).toBeVisible();
});

test('틀린 코드는 실패한다', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('학교 이메일').fill(`wrong-${Date.now()}@g.skku.edu`);
  await page.getByRole('button', { name: '인증 코드 받기' }).click();
  await page.getByLabel('인증 코드 1번째 자리').fill('000000');
  await expect(page.getByText('코드가 맞지 않거나 시간이 지났어요')).toBeVisible();
});
