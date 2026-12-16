// E2E: 인턴십·연구실 공고 — 3.8
import { expect, test } from '@playwright/test';
import { signUpNewStudent } from './helpers';

test('분류 탭 → 공고 카드 → 할 일에 넣기(두 번째는 이미 있음)', async ({ page }) => {
  await signUpNewStudent(page);
  await page
    .getByRole('navigation', { name: '주 메뉴' })
    .getByRole('link', { name: '인턴십·연구실' })
    .click();
  await expect(page.getByText('지원은 공고에 적힌 방법으로 직접 해 주세요', { exact: false })).toBeVisible();
  for (const tab of ['학부연구생', '연구조교', '인턴', 'TA', '단기 연구 프로젝트', '전체']) {
    await page.getByRole('tab', { name: tab }).click();
    await expect(page.getByRole('tab', { name: tab })).toHaveAttribute('aria-selected', 'true');
  }
  const cards = page.getByRole('article');
  await expect(cards.first().or(page.getByText('지금 모집 중인 공고가 없어요'))).toBeVisible();
  const withDeadline = cards
    .filter({ has: page.getByRole('button', { name: '할 일에 넣기', disabled: false }) })
    .first();
  test.skip((await withDeadline.count()) === 0, '마감일이 있는 공고가 없다');
  const title = await withDeadline.getAttribute('aria-label');
  await withDeadline.getByRole('button', { name: '할 일에 넣기' }).click();
  await expect(page.getByText('할 일에 추가되었습니다')).toBeVisible();
  await withDeadline.getByRole('button', { name: '할 일에 넣기' }).click();
  await expect(page.getByText('이미 할 일에 있어요')).toBeVisible();

  await page.goto('/');
  await expect(page.getByRole('list', { name: '할 일 목록' }).getByText(`[공고] ${title}`)).toBeVisible();
});
