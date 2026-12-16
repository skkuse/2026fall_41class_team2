// E2E: 내 기억 + 탈퇴 — 3.10, 3.1-9
import { expect, test } from '@playwright/test';
import { login, signUpNewStudent, studentNo } from './helpers';

test('종류별 기억, 학번 고치기, 탈퇴(이메일 다시 입력)', async ({ page }) => {
  const email = await signUpNewStudent(page);
  await page.getByRole('navigation', { name: '주 메뉴' }).getByRole('link', { name: '내 기억' }).click();

  const academic = page.getByRole('region', { name: '학번·이수 정보' });
  await expect(academic).toBeVisible();
  await expect(page.getByRole('region', { name: '관심 분야' })).toContainText('가입 질문');
  await expect(academic.getByRole('button', { name: '학번 지우기' })).toHaveCount(0);

  const next = studentNo(2025);
  await academic.getByRole('button', { name: '학번 고치기' }).click();
  await academic.getByRole('textbox', { name: '학번' }).fill(next);
  await academic.getByRole('button', { name: '저장' }).click();
  await expect(academic.getByText(next)).toBeVisible();
  await expect(academic.getByText('직접 수정').first()).toBeVisible();

  await expect(page.getByRole('link', { name: /이수 내역 \d+과목/ })).toHaveAttribute('href', '/graduation');

  // 탈퇴
  await page.getByRole('button', { name: '탈퇴', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: '정말 탈퇴할까요?' });
  await expect(dialog.getByRole('button', { name: '탈퇴' })).toBeDisabled();
  await dialog.getByLabel(/이메일/).fill(email);
  await dialog.getByRole('button', { name: '탈퇴' }).click();
  await page.waitForURL(/\/login/);

  // 같은 메일로 다시 들어오면 새 가입으로 시작한다
  await login(page, email);
  await expect(page).toHaveURL(/\/onboarding$/);
});
