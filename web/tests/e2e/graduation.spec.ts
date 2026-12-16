// E2E: 졸업요건 진단 — 3.6, M-07, M-08, M-17
import { expect, test } from '@playwright/test';
import { ask, enterTranscript, signUpNewStudent } from './helpers';

test('이수 내역 저장 → "졸업까지 뭐가 남았어?" → 영역별 남은 학점·근거 조항 → 오류 신고', async ({
  page,
}) => {
  await signUpNewStudent(page);
  await enterTranscript(page);
  const chat = page.getByRole('region', { name: '졸업요건 채팅' });
  await expect(chat.getByText('이름, 학번, 연락처 같은 개인정보는 입력하지 마세요')).toBeVisible();
  await expect(chat.getByLabel('오늘 남은 질문')).toContainText('20/20');

  const answer = await ask(page, '졸업까지 뭐가 남았어?');
  await expect(answer.getByRole('region', { name: '진단 결과' })).toBeVisible();
  await expect(answer.getByText('근거 조항')).toBeVisible();
  await expect(chat.getByLabel('오늘 남은 질문')).toContainText('19/20');

  await answer.getByRole('button', { name: '오류 신고' }).click();
  await page.getByLabel('무엇이 틀렸나요?').fill('E2E: 전공코어 남은 학점 확인 부탁드려요');
  await page.getByRole('button', { name: '신고', exact: true }).click();
  await expect(page.getByText(/신고했어요/)).toBeVisible();
  await chat.getByRole('button', { name: '내 신고' }).click();
  await expect(
    page.getByRole('dialog', { name: '내 신고' }).getByText('E2E: 전공코어 남은 학점 확인 부탁드려요'),
  ).toBeVisible();

  // 다시 열면 지난 대화를 그린다
  await page.reload();
  await expect(
    page.getByRole('region', { name: '졸업요건 채팅' }).getByText('졸업까지 뭐가 남았어?'),
  ).toBeVisible();
});
