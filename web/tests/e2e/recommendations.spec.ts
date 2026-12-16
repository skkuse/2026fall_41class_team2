// E2E: 맞춤 행사 추천 — 3.5, M-04, M-05
import { expect, test } from '@playwright/test';
import { signUpNewStudent } from './helpers';

test('가입 직후 추천 칸: 준비 중 → 카드(저장·관심 없음) 또는 빈 상태', async ({ page }) => {
  await signUpNewStudent(page);
  const panel = page.locator('#recommendations');
  await expect(panel.getByRole('heading', { name: '나를 위한 추천' })).toBeVisible();
  // 가입 직후 카드를 바로 한 번 만든다: 준비 중이면 5초마다 다시 불러온다(최대 2분)
  await expect(panel.getByText('추천을 준비하고 있어요')).toHaveCount(0, { timeout: 120_000 });

  const cards = panel.getByRole('article');
  if ((await cards.count()) === 0) {
    await expect(panel.getByText('이번 주에는 맞는 행사가 없습니다')).toBeVisible();
    return;
  }
  const first = cards.first();
  const title = await first.getAttribute('aria-label');
  await first.getByRole('button', { name: '저장' }).click();
  await expect(first.getByRole('button', { name: '저장됨' })).toBeVisible();
  await expect(first.getByRole('link', { name: /출처/ })).toHaveAttribute('rel', /noopener/);

  await page.getByRole('navigation', { name: '주 메뉴' }).getByRole('link', { name: '저장한 카드' }).click();
  await expect(page.getByRole('article', { name: title! })).toBeVisible();
  await page.getByRole('article', { name: title! }).getByRole('button', { name: '저장 취소' }).click();
  await expect(page.getByRole('article', { name: title! })).toHaveCount(0);

  await page.goto('/');
  if ((await cards.count()) > 1) {
    const second = cards.nth(1);
    const secondTitle = await second.getAttribute('aria-label');
    await second.getByRole('button', { name: '관심 없음' }).click();
    await expect(panel.getByRole('article', { name: secondTitle! })).toHaveCount(0);
  }
});
