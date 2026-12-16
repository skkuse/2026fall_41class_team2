// E2E: 학교 소식 — 3.4, M-12, M-13
import { expect, test } from '@playwright/test';
import { signUpNewStudent } from './helpers';

test('사이드바 소식 트리 → 목록(원문 새 탭) → 검색', async ({ page }) => {
  await signUpNewStudent(page);
  await page.getByRole('navigation', { name: '주 메뉴' }).getByRole('link', { name: '학교 전체' }).click();
  await expect(page).toHaveURL(/\/news\/school$/);
  await expect(page.getByRole('heading', { name: '학교 소식 · 학교 전체', level: 1 })).toBeVisible();

  const list = page.getByRole('region', { name: '소식 목록' });
  await expect(list.getByRole('status')).toHaveCount(0);
  const rows = list.getByRole('link');
  const count = await rows.count();
  if (count === 0) {
    await expect(list.getByText('아직 올라온 소식이 없어요')).toBeVisible();
    return;
  }
  await expect(rows.first()).toHaveAttribute('target', '_blank');
  await expect(rows.first()).toHaveAttribute('rel', /noopener/);

  const title = (await rows.first().locator('span').first().innerText()).slice(0, 4);
  await page.getByRole('searchbox', { name: '소식 검색' }).fill(title);
  await expect(rows.first()).toContainText(title);
  await page.getByRole('searchbox', { name: '소식 검색' }).fill('없는검색어zzzz');
  await expect(list.getByText(/에 맞는 소식이 없어요/)).toBeVisible();
});
