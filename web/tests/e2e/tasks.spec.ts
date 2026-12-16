// E2E: 할 일 관리 — 3.2, M-01, M-03
import { expect, test } from '@playwright/test';
import { addTask, kstDate, signUpNewStudent } from './helpers';

test('직접 추가 → 체크 → 예상 시간 고치기 → 지우기', async ({ page }) => {
  await signUpNewStudent(page);
  const title = `E2E 과제 ${Date.now()}`;
  await addTask(page, { title, kind: '과제', date: kstDate(2), time: '18:00', minutes: 90 });

  const list = page.getByRole('list', { name: '할 일 목록' });
  const row = list.getByTestId('task-row').filter({ hasText: title });

  // 체크(낙관적 갱신) 후 새로 고쳐도 완료로 남는다
  await row.getByRole('checkbox', { name: `${title} 완료` }).check();
  await expect(row.getByRole('checkbox', { name: `${title} 완료` })).toBeChecked();
  await page.reload();
  await expect(
    page
      .getByRole('list', { name: '할 일 목록' })
      .getByTestId('task-row')
      .filter({ hasText: title })
      .getByRole('checkbox'),
  ).toBeChecked();
  await row.getByRole('checkbox', { name: `${title} 완료` }).uncheck();

  // 예상 시간
  await row.getByRole('button', { name: new RegExp(`${title} 예상 시간 90분`) }).click();
  await row.getByLabel('예상 시간(분)').fill('45');
  await row.getByLabel('예상 시간(분)').press('Enter');
  await expect(row.getByRole('button', { name: new RegExp(`${title} 예상 시간 45분`) })).toBeVisible();

  // 지우기(직접 추가한 할 일만)
  await row.getByRole('button', { name: `${title} 지우기` }).click();
  await page.getByRole('dialog').getByRole('button', { name: '지우기' }).click();
  await expect(list.getByText(title)).toHaveCount(0);
});

test('i-Campus 주소 형식이 틀리면 저장 전에 막는다', async ({ page }) => {
  await signUpNewStudent(page);
  await page.getByRole('button', { name: '연동하기' }).click();
  const dialog = page.getByRole('dialog', { name: 'i-Campus 연동' });
  await dialog.getByLabel('일정 파일 주소').fill('http://example.com/calendar');
  await dialog.getByRole('button', { name: '연동' }).click();
  await expect(dialog.getByText('https://로 시작하고 .ics가 들어간 주소를 넣어 주세요')).toBeVisible();
});
