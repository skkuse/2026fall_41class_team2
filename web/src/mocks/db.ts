/** MSW가 쓰는 메모리 DB. 시험마다 resetMockDb()로 새로 만든다. */
import type { components } from '@/api/schema';
import { mockConfig } from './config';
import * as F from './fixtures';

type S = components['schemas'];
type TaskSeed = Omit<S['TaskOut'], 'display_state'>;

export type MockDb = ReturnType<typeof createDb>;

function createDb(now = Date.now()) {
  return {
    now,
    me: {
      onboarded: mockConfig.onboarded,
      email: 'student@g.skku.edu',
      role: mockConfig.role,
      student_no: mockConfig.onboarded ? '2024123456' : null,
      admission_year: mockConfig.onboarded ? 2024 : null,
      settings: {
        kind_order: ['lecture', 'quiz', 'assignment', 'exam', 'other'],
        settings_text: '동아리는 개발 동아리 위주로 보여 줘',
      },
      ics_connected: true,
      ics_last_synced_at: new Date(now - 12 * 60_000).toISOString(),
      chat_remaining_today: 17,
      target_semester: '2028-2',
      credits_per_semester: 18,
    } as S['MeResponse'],
    syncError: null as string | null,
    tasks: F.seedTasks(now) as TaskSeed[],
    candidates: F.seedCandidates(now),
    notices: F.seedNotices(now),
    mustKnow: F.seedMustKnow(now),
    cards: F.seedCards(now),
    savedExtra: F.seedSavedExtra(now),
    cardsStatus: 'ok' as 'ok' | 'preparing' | 'empty',
    cardsGeneratedAt: new Date(now - 6 * 3600_000).toISOString(),
    preparingPolls: 0,
    postings: F.seedPostings(now),
    links: F.seedLinks(now),
    gradMeta: structuredClone(F.GRAD_META),
    transcript: F.seedTranscript(now),
    history: F.seedHistory(now),
    roadmap: null as S['Roadmap'] | null,
    myReports: F.seedMyReports(now),
    adminReports: F.seedAdminReports(now),
    memory: F.seedMemory(now),
    metrics: F.seedMetrics(now),
    adminNotices: [] as S['AdminNoticeOut'][],
    seq: 10_000,
  };
}

export let db: MockDb = init();

function init(): MockDb {
  const d = createDb();
  d.adminNotices = F.seedAdminNotices(d.now, d.notices);
  return d;
}

export function resetMockDb(patch?: (d: MockDb) => void) {
  db = init();
  patch?.(db);
  return db;
}

export const nextId = () => ++db.seq;

const H = 3600_000;

export function displayState(t: TaskSeed, now = Date.now()): S['TaskOut']['display_state'] {
  if (t.status === 'done') return 'done';
  const due = new Date(t.due_at).getTime();
  if (due < now) return 'overdue';
  if (due <= now + 24 * H) return 'imminent';
  return 'todo';
}

export const withState = (t: TaskSeed): S['TaskOut'] => ({ ...t, display_state: displayState(t) });

const kstDate = (iso: string) => new Date(new Date(iso).getTime() + 9 * H).toISOString().slice(0, 10);

/** README 9.4 plan_today와 같은 규칙(웹 개발용 흉내). */
export function planToday(tasks: TaskSeed[], kindOrder: string[], now = Date.now()): S['PlanOut'] {
  const order = Object.fromEntries(kindOrder.map((k, i) => [k, i]));
  const items: { key: (string | number)[]; t: TaskSeed; group: 0 | 1 | 2 }[] = [];
  for (const t of tasks) {
    if (t.status === 'done') continue;
    const due = new Date(t.due_at).getTime();
    const group = due < now ? 1 : due <= now + 24 * H ? 0 : 2;
    if (group === 2 && due > now + 7 * 24 * H) continue;
    items.push({
      key: [group, kstDate(t.due_at), order[t.kind] ?? 9, due, t.estimated_minutes, t.task_id],
      t,
      group,
    });
  }
  items.sort((a, b) => {
    for (let i = 0; i < a.key.length; i++) {
      if (a.key[i] < b.key[i]) return -1;
      if (a.key[i] > b.key[i]) return 1;
    }
    return 0;
  });
  const names = ['imminent', 'overdue', 'rest'] as const;
  return {
    items: items.map((x, i) => ({ task_id: x.t.task_id, order: i + 1, group: names[x.group] })),
    total_minutes: items.slice(0, 10).reduce((s, x) => s + x.t.estimated_minutes, 0),
  };
}

export function banner(tasks: TaskSeed[], now = Date.now()): S['BannerSection'] {
  const kstNow = new Date(now + 9 * H);
  const dow = (kstNow.getUTCDay() + 6) % 7;
  const weekStart =
    Date.UTC(kstNow.getUTCFullYear(), kstNow.getUTCMonth(), kstNow.getUTCDate() - dow) - 9 * H;
  const weekEnd = weekStart + 7 * 24 * H;
  const week = tasks.filter((t) => {
    const d = new Date(t.due_at).getTime();
    return d >= weekStart && d < weekEnd;
  });
  const onTime = week.filter((t) => t.status === 'done' && t.done_at && t.done_at <= t.due_at);
  return {
    status: 'ok',
    imminent: tasks.filter((t) => displayState(t, now) === 'imminent').length,
    overdue: tasks.filter((t) => displayState(t, now) === 'overdue').length,
    week_total: week.length,
    week_done_on_time: onTime.length,
    missed: week.filter(
      (t) =>
        new Date(t.due_at).getTime() < now && !(t.status === 'done' && t.done_at && t.done_at <= t.due_at),
    ).length,
  };
}
