// E2E: 오늘의 플랜 — 3.3, M-03, M-06
import { expect, test } from '@playwright/test';
import { addTask, kstDate, signUpNewStudent } from './helpers';

test('같은 날 마감이면 종류 순서(강의 → 퀴즈 → 과제), 설정에서 순서를 바꾸면 다시 정렬', async ({ page }) => {
  await signUpNewStudent(page);
  const stamp = Date.now();
  const assignment = `E2E 과제 ${stamp}`;
  const lecture = `E2E 강의 ${stamp}`;
  const day = kstDate(3);
  await addTask(page, { title: assignment, kind: '과제', date: day, time: '09:00' });
  await addTask(page, { title: lecture, kind: '강의', date: day, time: '21:00' });

  const plan = page.getByRole('list', { name: '오늘의 플랜' });
  const order = async () => {
    const texts = await plan.getByRole('listitem').allInnerTexts();
    return [texts.findIndex((t) => t.includes(lecture)), texts.findIndex((t) => t.includes(assignment))];
  };
  await expect.poll(async () => (await order()).every((i) => i >= 0)).toBe(true);
  let [li, ai] = await order();
  expect(li).toBeLessThan(ai);

  // 설정: 과제를 맨 위로 → 플랜이 다시 정렬된다
  await page.getByRole('button', { name: '설정' }).first().click();
  const drawer = page.getByRole('dialog', { name: '설정' });
  await drawer.getByRole('button', { name: '과제 위로' }).click();
  await drawer.getByRole('button', { name: '과제 위로' }).click();
  await drawer.getByRole('button', { name: '저장' }).click();
  await expect(drawer.getByText('저장했어요. 추천 카드를 다시 만들고 있어요.')).toBeVisible();
  await drawer.getByRole('button', { name: '닫기' }).first().click();

  await page.getByRole('button', { name: '재설정' }).click();
  await expect
    .poll(async () => {
      [li, ai] = await order();
      return ai < li;
    })
    .toBe(true);
});
