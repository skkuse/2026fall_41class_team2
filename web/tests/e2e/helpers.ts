/**
 * E2E 공통 도우미. 실제 스택(web 5173, backend 8000 AGENT_MODE=fake, 로컬 Supabase + Mailpit)에서 돈다.
 * 로그인 코드는 Mailpit API에서 읽는다: 메일 본문 "SKKEY 인증 코드: NNNNNN".
 */
import { expect, type APIRequestContext, type Page } from '@playwright/test';

export const MAILPIT_URL = process.env.MAILPIT_URL ?? 'http://127.0.0.1:54324';
export const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL ?? 'admin-e2e@g.skku.edu';

export function uniqueEmail(prefix = 'e2e'): string {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e4)}@g.skku.edu`;
}

/** 2024학번(과목 단위 진단·로드맵까지 지원하는 학번) 학번 하나를 만든다. */
export function studentNo(year = 2024): string {
  return `${year}${String(Math.floor(Math.random() * 1e6)).padStart(6, '0')}`;
}

type MailpitList = { messages: { ID: string; Created: string; To: { Address: string }[] }[] };
type MailpitMessage = { Text?: string; HTML?: string };

/** 그 주소로 `since` 이후 온 가장 최근 메일에서 6자리 코드를 꺼낸다(최대 30초 기다림). */
export async function fetchOtp(request: APIRequestContext, email: string, since: number): Promise<string> {
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    const list = (await (await request.get(`${MAILPIT_URL}/api/v1/messages?limit=50`)).json()) as MailpitList;
    const hit = list.messages
      .filter((m) => m.To.some((t) => t.Address.toLowerCase() === email.toLowerCase()))
      .filter((m) => new Date(m.Created).getTime() >= since - 5_000)
      .sort((a, b) => b.Created.localeCompare(a.Created))[0];
    if (hit) {
      const msg = (await (
        await request.get(`${MAILPIT_URL}/api/v1/message/${hit.ID}`)
      ).json()) as MailpitMessage;
      const body = `${msg.Text ?? ''} ${(msg.HTML ?? '').replace(/<[^>]+>/g, '')}`;
      const m = /SKKEY 인증 코드:\s*(\d{6})/.exec(body);
      if (m) return m[1];
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`Mailpit에서 ${email}의 인증 코드를 찾지 못했어요`);
}

/** 로그인 화면에서 이메일 → 코드 입력까지. 끝나면 홈이나 /onboarding에 있다. */
export async function login(page: Page, email: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('학교 이메일').fill(email);
  const since = Date.now();
  await page.getByRole('button', { name: '인증 코드 받기' }).click();
  await expect(page.getByRole('heading', { name: '인증 코드 입력' })).toBeVisible();
  const code = await fetchOtp(page.request, email, since);
  // 첫 칸에 6자리를 한 번에 넣으면 붙여넣기처럼 칸마다 나뉜다.
  await page.getByLabel('인증 코드 1번째 자리').fill(code);
  await page.waitForURL((url) => url.pathname === '/' || url.pathname === '/onboarding', { timeout: 20_000 });
}

/** 가입 단계(③ 동의 ④ 가입 질문)를 마친다. */
export async function completeOnboarding(
  page: Page,
  opts: { studentNo?: string; interests?: string[] } = {},
) {
  await expect(page).toHaveURL(/\/onboarding$/);
  await page.getByLabel('모두 확인했고 동의합니다').check();
  await page.getByRole('button', { name: '다음' }).click();
  await page.getByLabel('학번').fill(opts.studentNo ?? studentNo());
  for (const name of opts.interests ?? ['AI·머신러닝', '웹·앱 개발']) {
    await page.getByRole('button', { name, exact: true }).click();
  }
  await page.getByRole('button', { name: '등록' }).click();
  await expect(page.getByText('가입되었습니다')).toBeVisible();
  await page.waitForURL((url) => url.pathname === '/');
}

/** 새 학생으로 가입해 홈까지 온다. */
export async function signUpNewStudent(page: Page, opts: { studentNo?: string } = {}): Promise<string> {
  const email = uniqueEmail();
  await login(page, email);
  await completeOnboarding(page, opts);
  await expect(page.getByRole('heading', { name: '홈', level: 1 })).toBeVisible();
  return email;
}

/** 로그인하고 가입 전이면 가입까지 마친다(운영자 계정처럼 이미 있을 수 있는 계정용). */
export async function loginOrSignUp(page: Page, email: string): Promise<void> {
  await login(page, email);
  if (new URL(page.url()).pathname === '/onboarding') await completeOnboarding(page);
}

export async function logout(page: Page): Promise<void> {
  await page.getByRole('button', { name: '프로필 메뉴' }).click();
  await page.getByRole('menuitem', { name: '로그아웃' }).click();
  await page.waitForURL(/\/login/);
}

/** KST 날짜("YYYY-MM-DD")를 지금부터 n일 뒤로 */
export function kstDate(daysFromNow: number): string {
  const d = new Date(Date.now() + 9 * 3600_000 + daysFromNow * 86_400_000);
  return d.toISOString().slice(0, 10);
}

/** 홈의 할 일 칸에서 직접 추가 */
export async function addTask(
  page: Page,
  t: { title: string; kind?: string; date: string; time: string; minutes?: number },
) {
  const panel = page.locator('#tasks');
  await panel.getByRole('button', { name: '추가', exact: true }).first().click();
  const form = page.getByRole('form', { name: '할 일 직접 추가' });
  await form.getByLabel('제목').fill(t.title);
  if (t.kind) await form.getByLabel('종류').selectOption({ label: t.kind });
  await form.getByLabel('마감 날짜').fill(t.date);
  await form.getByLabel('마감 시각').fill(t.time);
  if (t.minutes) await form.getByLabel('예상 시간(분)').fill(String(t.minutes));
  await form.getByRole('button', { name: '추가' }).click();
  await expect(page.getByRole('list', { name: '할 일 목록' }).getByText(t.title)).toBeVisible();
}

export async function enterTranscript(page: Page) {
  await page.goto('/graduation');
  const transcript = page.locator('#transcript');
  await expect(transcript.getByRole('heading', { name: '이수 내역' })).toBeVisible();
  await expect(transcript.getByRole('status')).toHaveCount(0);
  // 과목 코드 자동 완성으로 두 과목을 넣는다
  for (const [i, code] of [
    [1, 'SWE2015'],
    [2, 'SWE2001'],
  ] as const) {
    await transcript.getByRole('button', { name: '과목 추가' }).click();
    await transcript.getByRole('combobox', { name: `${i}번째 과목 코드` }).fill(code);
    await transcript.getByRole('option').filter({ hasText: code }).first().click();
    await transcript.getByRole('textbox', { name: `${i}번째 이수 학기` }).fill('2024-2');
  }
  await expect(transcript.getByRole('textbox', { name: '1번째 과목명' })).not.toHaveValue('');
  await transcript.getByRole('button', { name: '저장' }).click();
  await expect(page.getByText('이수 내역을 저장했어요')).toBeVisible();
}

export async function ask(page: Page, text: string) {
  const chat = page.getByRole('region', { name: '졸업요건 채팅' });
  await chat.getByRole('textbox', { name: '질문 입력' }).fill(text);
  await chat.getByRole('textbox', { name: '질문 입력' }).press('Enter');
  const answer = chat.getByTestId('assistant-turn').last();
  // 진행 상태 → 끝(오류 신고 버튼이 나오면 done)
  await expect(answer.getByRole('button', { name: '오류 신고' }).or(answer.getByRole('alert'))).toBeVisible({
    timeout: 30_000,
  });
  return answer;
}
