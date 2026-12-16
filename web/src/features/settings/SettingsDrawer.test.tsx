// 설정 서랍: 오늘의 플랜 종류 순서(M-03, M-06), 추천에 바라는 점(M-05)
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { setMockScenario } from '@/mocks/config';
import { db } from '@/mocks/db';
import { renderApp } from '@/test/utils';
import { SETTINGS_FALLBACK } from './SettingsDrawer';

async function open() {
  const user = userEvent.setup();
  renderApp('/');
  await user.click(await screen.findByRole('button', { name: '설정' }));
  return { user, drawer: await screen.findByRole('dialog', { name: '설정' }) };
}

describe('SettingsDrawer', () => {
  it('저장해 둔 값을 불러오고, 위·아래 버튼으로 순서를 바꿔 저장한다', async () => {
    const { user, drawer } = await open();
    const textarea = await within(drawer).findByRole('textbox', { name: '추천에 바라는 점' });
    expect(textarea).toHaveValue('동아리는 개발 동아리 위주로 보여 줘');
    await user.click(within(drawer).getByRole('button', { name: '퀴즈 위로' }));
    await user.click(within(drawer).getByRole('button', { name: '저장' }));
    await waitFor(() =>
      expect(db.me.settings?.kind_order).toEqual(['quiz', 'lecture', 'assignment', 'exam', 'other']),
    );
  });

  it('글을 바꿔 저장하면 해석 결과를 칩으로 보여준다', async () => {
    const { user, drawer } = await open();
    const textarea = await within(drawer).findByRole('textbox', { name: '추천에 바라는 점' });
    await user.clear(textarea);
    await user.type(textarea, '동아리는 개발 동아리만, AI 연구실도 궁금해');
    await user.click(within(drawer).getByRole('button', { name: '저장' }));
    const result = await within(drawer).findByRole('region', { name: '해석 결과' });
    expect(within(result).getByText('포함: 개발 동아리')).toBeInTheDocument();
    expect(within(result).getByText('기억: AI 연구실에 관심')).toBeInTheDocument();
  });

  it('LLM을 쓸 수 없으면 원문 그대로 저장했다고 알린다', async () => {
    setMockScenario('llm_down');
    const { user, drawer } = await open();
    const textarea = await within(drawer).findByRole('textbox', { name: '추천에 바라는 점' });
    await user.clear(textarea);
    await user.type(textarea, '체육 행사는 빼 줘');
    await user.click(within(drawer).getByRole('button', { name: '저장' }));
    expect(await within(drawer).findByText(SETTINGS_FALLBACK)).toBeInTheDocument();
  });

  it('500자를 넘으면 남은 글자 대신 넘은 글자를 보여준다', async () => {
    const { user, drawer } = await open();
    const textarea = await within(drawer).findByRole('textbox', { name: '추천에 바라는 점' });
    await user.clear(textarea);
    await user.click(textarea);
    await user.paste('가'.repeat(505));
    expect(within(drawer).getByText('5자 넘음')).toBeInTheDocument();
  });
});
