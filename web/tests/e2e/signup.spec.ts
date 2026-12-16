// E2E: 가입(동의 포함) — 로그인·가입 3.1, M-14
import { expect, test } from '@playwright/test';
import { completeOnboarding, login, studentNo, uniqueEmail } from './helpers';

test('학교 메일이 아니면 코드를 보내지 않는다', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('학교 이메일').fill('someone@gmail.com');
  await page.getByRole('button', { name: '인증 코드 받기' }).click();
  await expect(page.getByText('학교 이메일(@skku.edu, @g.skku.edu)만 쓸 수 있어요')).toBeVisible();
  await expect(page.getByLabel('인증 코드 1번째 자리')).toHaveCount(0);
});

test('처음 로그인하면 동의 → 가입 질문을 거쳐 홈으로 간다', async ({ page }) => {
  const email = uniqueEmail('signup');
  await login(page, email);
  await expect(page).toHaveURL(/\/onboarding$/);

  // ③ 동의: 체크해야 다음으로
  await expect(page.getByRole('heading', { name: '개인정보 수집·이용 동의' })).toBeVisible();
  await expect(page.getByRole('note', { name: 'LLM 처리 안내' })).toContainText('OpenAI');
  await expect(page.getByRole('button', { name: '다음' })).toBeDisabled();

  const no = studentNo(2024);
  await completeOnboarding(page, {
    studentNo: no,
    interests: ['AI·머신러닝', '연구·대학원', '알고리즘·대회'],
  });
  await expect(page.getByRole('region', { name: '경고 배너' })).toBeVisible();

  // 프로필 메뉴에 학번이 보인다
  await page.getByRole('button', { name: '프로필 메뉴' }).click();
  await expect(page.getByRole('menu')).toContainText(no);
});
