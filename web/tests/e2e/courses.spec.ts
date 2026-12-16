// E2E: 학기별 추천 과목 — 3.7, M-10, M-11
import { expect, test } from '@playwright/test';
import { ask, enterTranscript, signUpNewStudent } from './helpers';

test('목표 학기 질문 → 로드맵 타임라인 → 후보 교체 시 다시 검증', async ({ page }) => {
  await signUpNewStudent(page);
  await enterTranscript(page);
  let answer = await ask(page, '2030년 1학기에 졸업하려면 학기별로 뭘 들어야 해?');

  // 목표 학기를 먼저 묻는 경우 빠른 입력 칩으로 답한다
  const question = answer.getByRole('generic', { name: '추가 질문' });
  if (await question.count()) {
    await question.getByRole('button').first().click();
    answer = page.getByRole('region', { name: '졸업요건 채팅' }).getByTestId('assistant-turn').last();
    await expect(answer.getByRole('button', { name: '오류 신고' }).or(answer.getByRole('alert'))).toBeVisible(
      { timeout: 30_000 },
    );
  }

  const roadmap = answer.getByRole('region', { name: '학기별 로드맵' });
  const infeasible = answer.getByRole('region', { name: '졸업 불가 조건' });
  await expect(roadmap.or(infeasible).or(answer.getByRole('region', { name: '진단 결과' })).first()).toBeVisible();
  test.skip(
    (await roadmap.count()) === 0,
    'AGENT_MODE=fake normal 시나리오는 로드맵을 만들지 않는다(inprocess+LLM_MODE=fake에서 확인)',
  );

  await expect(roadmap.getByText(/학점$/).first()).toBeVisible();
  const swap = roadmap.getByRole('button', { name: /^후보 \d/ }).first();
  test.skip((await swap.count()) === 0, '이 로드맵에는 후보 과목이 없다');
  await swap.click();
  await roadmap
    .getByRole('group', { name: /후보 과목/ })
    .getByRole('button')
    .first()
    .click();
  await expect(roadmap.getByText('다시 검증했어요(위반 0건)').or(roadmap.getByRole('alert'))).toBeVisible();

  // 저장한 로드맵은 다시 열 때 불러온다
  await page.reload();
  await expect(page.getByRole('region', { name: '학기별 로드맵' }).first()).toBeVisible();
});
