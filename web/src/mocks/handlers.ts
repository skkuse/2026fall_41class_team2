/** 모든 엔드포인트의 MSW 핸들러 (README 12.5). */
import { delay, http, HttpResponse } from 'msw';
import type { components } from '@/api/schema';
import { env } from '@/env';
import { chatSteps, sseStream } from './chat';
import { mockConfig } from './config';
import { banner, db, displayState, nextId, planToday, withState } from './db';
import { belowTarget, fakeRoadmap, INTERESTS } from './fixtures';

type S = components['schemas'];

export const API = env.apiUrl;
const u = (path: string) => `${API}${path}`;

export function apiError(status: number, code: string, message: string, details?: Record<string, unknown>) {
  return HttpResponse.json({ error: { code, message, details: details ?? null } }, { status });
}

async function wait() {
  if (mockConfig.latency > 0) await delay(mockConfig.latency);
}

function guard(request: Request, opts: { allowPreOnboarding?: boolean; admin?: boolean } = {}) {
  if (!request.headers.get('Authorization')) return apiError(401, 'unauthorized', '다시 로그인해 주세요.');
  if (!opts.allowPreOnboarding && !db.me.onboarded)
    return apiError(403, 'onboarding_required', '가입 질문을 먼저 마쳐 주세요.');
  if (opts.admin && db.me.role !== 'admin') return apiError(403, 'forbidden', '운영자만 쓸 수 있어요.');
  return null;
}

const now = () => Date.now();
const iso = (t = now()) => new Date(t).toISOString();

function homeTasks() {
  const t = now();
  const from = t - 14 * 864e5;
  const to = t + 30 * 864e5;
  const todayKst = new Date(t + 9 * 3600_000).toISOString().slice(0, 10);
  return db.tasks
    .filter((x) => {
      const due = new Date(x.due_at).getTime();
      if (x.status === 'todo') return due >= from && due <= to;
      return (
        x.done_at &&
        new Date(new Date(x.done_at).getTime() + 9 * 3600_000).toISOString().slice(0, 10) === todayKst
      );
    })
    .sort((a, b) => a.due_at.localeCompare(b.due_at))
    .slice(0, 50)
    .map(withState);
}

function currentCards(): S['CardsSection'] {
  if (db.cardsStatus === 'preparing') {
    db.preparingPolls += 1;
    // 세 번 불러오면 준비가 끝난 것으로 본다.
    if (db.preparingPolls >= 3) {
      db.cardsStatus = db.cards.length ? 'ok' : 'empty';
      db.cardsGeneratedAt = iso();
      db.preparingPolls = 0;
    } else return { status: 'preparing', generated_at: db.cardsGeneratedAt, items: [] };
  }
  const items = db.cards.filter((c) => c.reaction !== 'not_interested').slice(0, 6);
  return { status: items.length ? 'ok' : 'empty', generated_at: db.cardsGeneratedAt, items };
}

export const handlers = [
  /* ───────── 계정·메타 ───────── */
  http.get(u('/meta/interests'), async ({ request }) => {
    await wait();
    return guard(request, { allowPreOnboarding: true }) ?? HttpResponse.json({ interests: INTERESTS });
  }),
  http.get(u('/me'), async ({ request }) => {
    await wait();
    const g = guard(request, { allowPreOnboarding: true });
    if (g) return g;
    if (!db.me.onboarded) return HttpResponse.json({ onboarded: false, email: db.me.email });
    return HttpResponse.json(db.me);
  }),
  http.post(u('/me/onboarding'), async ({ request }) => {
    await wait();
    const g = guard(request, { allowPreOnboarding: true });
    if (g) return g;
    const body = (await request.json()) as S['OnboardingRequest'];
    if (!body.consent)
      return apiError(422, 'validation_error', '개인정보 수집·이용에 동의해야 가입할 수 있어요.');
    if (!/^20\d{8}$/.test(body.student_no))
      return apiError(422, 'validation_error', '학번 형식을 확인해 주세요.', {
        student_no: '20으로 시작하는 10자리',
      });
    if (body.interests.length < 1 || body.interests.length > 5)
      return apiError(422, 'validation_error', '관심 분야는 1~5개 골라 주세요.');
    Object.assign(db.me, {
      onboarded: true,
      student_no: body.student_no,
      admission_year: Number(body.student_no.slice(0, 4)),
    });
    db.cardsStatus = 'preparing';
    db.preparingPolls = 0;
    return HttpResponse.json({ ok: true }, { status: 201 });
  }),
  http.put(u('/me/settings'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const body = (await request.json()) as S['SettingsRequest'];
    if (new Set(body.kind_order).size !== 5)
      return apiError(422, 'validation_error', '종류 순서를 확인해 주세요.');
    const changed = (body.settings_text ?? null) !== (db.me.settings?.settings_text ?? null);
    db.me.settings = { kind_order: body.kind_order, settings_text: body.settings_text ?? null };
    let interpreted: S['InterpretedSettings'] | null = null;
    const fallback = changed && mockConfig.scenario === 'llm_down';
    if (changed && body.settings_text && !fallback) {
      await delay(mockConfig.latency * 3);
      const text = body.settings_text;
      interpreted = {
        preferences: [`포함: ${text.includes('동아리') ? '개발 동아리' : text.slice(0, 12)}`],
        facts: /연구실|대학원/.test(text) ? ['AI 연구실에 관심'] : [],
      };
    }
    if (changed) {
      db.cardsStatus = 'preparing';
      db.preparingPolls = 0;
    }
    return HttpResponse.json({
      kind_order: body.kind_order,
      settings_text: body.settings_text ?? null,
      interpreted,
      fallback,
    });
  }),
  http.put(u('/me/ics-link'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const { url } = (await request.json()) as S['IcsLinkRequest'];
    if (!url.startsWith('https://') || !url.includes('.ics') || url.includes('fail'))
      return apiError(422, 'ics_fetch_failed', '일정 파일을 읽지 못했어요. 주소를 다시 확인해 주세요.');
    db.me.ics_connected = true;
    db.me.ics_last_synced_at = iso();
    return HttpResponse.json({ ics_connected: true, last_synced_at: iso(), imported: 7 });
  }),
  http.delete(u('/me/ics-link'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    db.me.ics_connected = false;
    db.me.ics_last_synced_at = null;
    db.tasks = db.tasks.filter((t) => !(t.source === 'ics' && t.status === 'todo'));
    return HttpResponse.json({ ok: true });
  }),
  http.delete(u('/me'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    db.me.onboarded = false;
    return new HttpResponse(null, { status: 204 });
  }),

  /* ───────── 홈·할 일·플랜 ───────── */
  http.get(u('/home'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const order = db.me.settings?.kind_order ?? ['lecture', 'quiz', 'assignment', 'exam', 'other'];
    const t = now();
    const body: S['HomeResponse'] = {
      banner: banner(db.tasks, t),
      tasks: {
        status: 'ok',
        items: homeTasks(),
        ics_connected: !!db.me.ics_connected,
        last_synced_at: db.me.ics_last_synced_at ?? null,
        sync_error: db.syncError,
      },
      candidates: { status: 'ok', count: db.candidates.length },
      plan: { status: 'ok', ...planToday(db.tasks, order, t) },
      must_know: { status: 'ok', items: db.mustKnow },
      cards: currentCards(),
    };
    return HttpResponse.json(body);
  }),
  http.get(u('/tasks'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const status = new URL(request.url).searchParams.get('status');
    const items = db.tasks
      .filter((t) => !status || t.status === status)
      .slice(0, 500)
      .map(withState);
    return HttpResponse.json({ items });
  }),
  http.post(u('/tasks'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const b = (await request.json()) as S['TaskCreate'];
    if (!b.title?.trim() || b.title.length > 100)
      return apiError(422, 'validation_error', '제목은 1~100자예요.');
    if (new Date(b.due_at).getTime() <= now())
      return apiError(422, 'validation_error', '마감은 지금 이후여야 해요.');
    const defaults = { lecture: 60, quiz: 30, assignment: 120, exam: 120, other: 30 };
    const task = {
      task_id: nextId(),
      source: 'manual' as const,
      title: b.title.trim(),
      kind: b.kind,
      due_at: b.due_at,
      status: 'todo' as const,
      done_at: null,
      estimated_minutes: b.estimated_minutes ?? defaults[b.kind],
      course_name: null,
      url: null,
      deletable: true,
    };
    db.tasks.push(task);
    return HttpResponse.json(withState(task), { status: 201 });
  }),
  http.patch(u('/tasks/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const t = db.tasks.find((x) => x.task_id === Number(params.id));
    if (!t) return apiError(404, 'not_found', '할 일을 찾을 수 없어요.');
    const b = (await request.json()) as S['TaskPatch'];
    if (b.estimated_minutes != null) {
      if (b.estimated_minutes < 5 || b.estimated_minutes > 600)
        return apiError(422, 'validation_error', '5~600분으로 적어 주세요.');
      t.estimated_minutes = b.estimated_minutes;
    }
    if (b.status) {
      t.status = b.status;
      t.done_at = b.status === 'done' ? iso() : null;
    }
    return HttpResponse.json(withState(t));
  }),
  http.delete(u('/tasks/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const t = db.tasks.find((x) => x.task_id === Number(params.id));
    if (!t) return apiError(404, 'not_found', '할 일을 찾을 수 없어요.');
    if (!t.deletable) return apiError(403, 'forbidden', '이 할 일은 지울 수 없어요.');
    db.tasks = db.tasks.filter((x) => x !== t);
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(u('/tasks/candidates'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json(db.candidates.map(({ posted_at: _p, ...c }) => c));
  }),
  http.post(u('/tasks/candidates/:id/accept'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const c = db.candidates.find((x) => x.notice_id === Number(params.id));
    if (!c) return apiError(404, 'not_found', '기한 후보를 찾을 수 없어요.');
    db.candidates = db.candidates.filter((x) => x !== c);
    const task = {
      task_id: nextId(),
      source: 'notice' as const,
      title: c.title,
      kind: 'other' as const,
      due_at: c.deadline,
      status: 'todo' as const,
      done_at: null,
      estimated_minutes: 30,
      course_name: null,
      url: c.url,
      deletable: true,
    };
    db.tasks.push(task);
    return HttpResponse.json(withState(task), { status: 201 });
  }),
  http.post(u('/tasks/candidates/:id/dismiss'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    db.candidates = db.candidates.filter((x) => x.notice_id !== Number(params.id));
    return HttpResponse.json({ ok: true });
  }),
  http.post(u('/plan/reset'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    return HttpResponse.json({ plan: planToday(db.tasks, db.me.settings?.kind_order ?? []) });
  }),

  /* ───────── 소식·추천·공고·링크 ───────── */
  http.get(u('/notices'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const sp = new URL(request.url).searchParams;
    const category = sp.get('category');
    const q = (sp.get('q') ?? '').trim();
    const cursor = Number(sp.get('cursor') ?? 0);
    const all = db.notices
      .filter((n) => !category || n.category === category)
      .filter((n) => !q || n.title.includes(q) || n.summary.includes(q))
      .sort((a, b) => b.posted_at.localeCompare(a.posted_at));
    const page = all.slice(cursor, cursor + 20);
    return HttpResponse.json({
      items: page,
      next_cursor: cursor + 20 < all.length ? String(cursor + 20) : null,
    });
  }),
  http.get(u('/must-know'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json({ items: db.mustKnow });
  }),
  http.get(u('/recommendations'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const saved = new URL(request.url).searchParams.get('saved') === 'true';
    if (saved) {
      const items = [
        ...db.cards.filter((c) => c.reaction === 'saved'),
        ...db.savedExtra.filter((c) => c.reaction === 'saved'),
      ];
      return HttpResponse.json({
        status: items.length ? 'ok' : 'empty',
        generated_at: db.cardsGeneratedAt,
        items,
      });
    }
    const c = currentCards();
    return HttpResponse.json({
      status: c.status === 'error' ? 'ok' : c.status,
      generated_at: c.generated_at,
      items: c.items ?? [],
    });
  }),
  http.post(u('/recommendations/:id/reaction'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const id = Number(params.id);
    const card = db.cards.find((c) => c.rec_id === id) ?? db.savedExtra.find((c) => c.rec_id === id);
    if (!card) return apiError(404, 'not_found', '카드를 찾을 수 없어요.');
    const { reaction } = (await request.json()) as S['ReactionRequest'];
    card.reaction = reaction;
    return HttpResponse.json({ rec_id: id, reaction });
  }),
  http.get(u('/postings'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const category = new URL(request.url).searchParams.get('category');
    const t = now();
    const items = db.postings.filter(
      (p) =>
        p.status === 'open' &&
        (!p.deadline || new Date(p.deadline).getTime() > t) &&
        (!category || p.category === category),
    );
    return HttpResponse.json({ items });
  }),
  http.post(u('/postings/:id/to-tasks'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const p = db.postings.find((x) => x.posting_id === Number(params.id));
    if (!p) return apiError(404, 'not_found', '공고를 찾을 수 없어요.');
    if (!p.deadline) return apiError(422, 'validation_error', '마감일이 있는 공고만 넣을 수 있어요.');
    const title = `[공고] ${p.title}`;
    const exists = db.tasks.find((t) => t.source === 'posting' && t.title === title);
    if (exists) return HttpResponse.json({ already: true, task_id: exists.task_id });
    const task_id = nextId();
    db.tasks.push({
      task_id,
      source: 'posting',
      title,
      kind: 'other',
      due_at: p.deadline,
      status: 'todo',
      done_at: null,
      estimated_minutes: 30,
      course_name: null,
      url: p.source_url,
      deletable: true,
    });
    return HttpResponse.json({ already: false, task_id });
  }),
  http.get(u('/links'), async ({ request }) => {
    await wait();
    return (
      guard(request) ??
      HttpResponse.json({ items: [...db.links].sort((a, b) => a.sort_order - b.sort_order) })
    );
  }),

  /* ───────── 졸업요건 ───────── */
  http.get(u('/graduation/meta'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json(db.gradMeta);
  }),
  http.get(u('/transcript'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json(db.transcript);
  }),
  http.put(u('/transcript'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const body = (await request.json()) as S['TranscriptPut'];
    const areas = new Set((db.gradMeta.areas ?? []).filter((a) => a.input).map((a) => a.id));
    const codes = new Set<string>();
    for (const r of body.records) {
      if (!areas.has(r.area))
        return apiError(422, 'validation_error', '영역 목록에 없는 영역이에요.', { area: r.area });
      if (r.course_code) {
        if (codes.has(r.course_code))
          return apiError(422, 'validation_error', '같은 과목 코드가 두 번 있어요.', {
            course_code: r.course_code,
          });
        codes.add(r.course_code);
      }
    }
    db.transcript = {
      records: body.records.map((r, i) => ({
        ...r,
        record_id: i + 1,
        course_code: r.course_code ?? null,
        course_name: r.course_name ?? null,
        semester: r.semester ?? null,
      })),
      evaluations: body.evaluations ?? {},
      updated_at: iso(),
    };
    return HttpResponse.json(db.transcript);
  }),
  http.post(u('/graduation/chat'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const { message } = (await request.json()) as S['ChatRequest'];
    if (message.length > 500) return apiError(422, 'input_too_long', '질문은 500자까지 쓸 수 있어요.');
    const remaining = db.me.chat_remaining_today ?? 20;
    if (remaining <= 0)
      return apiError(429, 'chat_limit_exceeded', '오늘 질문을 모두 썼어요. 내일 다시 물어봐 주세요.');
    db.me.chat_remaining_today = remaining - 1;
    const userMsg = nextId();
    const msgId = nextId();
    const roadmapId = `plan-${msgId}`;
    const steps = chatSteps(mockConfig.scenario, message, {
      msgId,
      remaining: remaining - 1,
      roadmapId,
      timeoutMs: mockConfig.timeoutMs,
    });
    const result = steps.find((s) => s.event === 'result')?.data as S['ResultData'] | undefined;
    if (result?.roadmap) db.roadmap = result.roadmap;
    db.history.push(
      { msg_id: userMsg, role: 'user', content: message, created_at: iso(), payload: null },
      {
        msg_id: msgId,
        role: 'assistant',
        content: steps
          .filter((s) => s.event === 'token')
          .map((s) => (s.data as { text: string }).text)
          .join(''),
        created_at: iso(now() + 1),
        payload: { result: result ?? null },
      },
    );
    return new HttpResponse(sseStream(steps, mockConfig.streamDelay), {
      headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' },
    });
  }),
  http.get(u('/graduation/history'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json({ items: db.history.slice(-30) });
  }),
  http.get(u('/roadmap'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json(db.roadmap);
  }),
  http.post(u('/roadmap/verify'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const body = (await request.json()) as S['RoadmapVerifyRequest'];
    const base = db.roadmap && db.roadmap.plan_id === body.plan_id ? db.roadmap : fakeRoadmap(body.plan_id);
    const next = structuredClone(base);
    for (const ch of body.changes) {
      const sem = next.semesters.find((s) => s.semester === ch.semester);
      const idx = sem?.courses.findIndex((c) => c.code === ch.replace) ?? -1;
      if (!sem || idx < 0) return apiError(404, 'not_found', '바꿀 과목을 찾을 수 없어요.');
      // 이미 다른 학기에 있는 과목으로 바꾸면 중복 위반.
      const dup = next.semesters.some((s) => s.courses.some((c) => c.code === ch.with));
      if (dup)
        return apiError(422, 'roadmap_invalid', '바꾼 로드맵이 검증을 통과하지 못했어요.', {
          violations: [
            {
              type: 'duplicate',
              semester: ch.semester,
              course: ch.with,
              detail: `${ch.with}이(가) 이미 다른 학기에 배치되어 있어요`,
            },
          ],
        });
      const info = db.gradMeta.courses?.find((c) => c.code === ch.with);
      const old = sem.courses[idx];
      sem.courses[idx] = {
        ...old,
        code: ch.with,
        name: info?.name ?? ch.with,
        credit: info?.credit ?? old.credit,
      };
      sem.candidates = {
        ...sem.candidates,
        [old.area]: [old.code!, ...(sem.candidates?.[old.area] ?? []).filter((c) => c !== ch.with)],
      };
      sem.total_credit = sem.courses.reduce((s, c) => s + c.credit, 0);
      if (sem.total_credit > next.credits_per_semester)
        return apiError(422, 'roadmap_invalid', '바꾼 로드맵이 검증을 통과하지 못했어요.', {
          violations: [
            {
              type: 'credit_cap',
              semester: ch.semester,
              course: ch.with,
              detail: `${ch.semester} 학점이 ${next.credits_per_semester}학점을 넘어요`,
            },
          ],
        });
    }
    next.plan_id = `plan-${nextId()}`;
    db.roadmap = next;
    return HttpResponse.json(next);
  }),
  http.post(u('/reports'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const b = (await request.json()) as S['ReportCreate'];
    if (!b.content?.trim() || b.content.length > 500)
      return apiError(422, 'validation_error', '신고 내용은 1~500자예요.');
    const r: S['ReportOut'] = {
      report_id: nextId(),
      msg_id: b.msg_id ?? null,
      kind: 'student',
      content: b.content.trim(),
      status: 'open',
      resolution: null,
      created_at: iso(),
      resolved_at: null,
      admin_note: null,
      ref_url: null,
    };
    db.myReports.unshift(r);
    db.adminReports.unshift({ ...r, question: null, answer: null, answer_payload: null });
    return HttpResponse.json(r, { status: 201 });
  }),
  http.get(u('/reports/mine'), async ({ request }) => {
    await wait();
    return guard(request) ?? HttpResponse.json({ items: db.myReports });
  }),

  /* ───────── 내 기억 ───────── */
  http.get(u('/memory'), async ({ request }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const records = db.transcript.records;
    return HttpResponse.json({
      items: db.memory,
      transcript_summary: {
        courses: records.filter((r) => r.course_code || r.course_name).length,
        credits: records.reduce((s, r) => s + r.credit, 0),
      },
    });
  }),
  http.patch(u('/memory/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const m = db.memory.find((x) => x.memory_id === Number(params.id));
    if (!m) return apiError(404, 'not_found', '기억을 찾을 수 없어요.');
    if (!m.editable) return apiError(403, 'forbidden', '이 기억은 고칠 수 없어요.');
    const b = (await request.json()) as S['MemoryPatch'];
    if (m.key) {
      if (m.key === 'student_no' && !/^20\d{8}$/.test(String(b.value)))
        return apiError(422, 'validation_error', '학번 형식을 확인해 주세요.');
      m.value = b.value;
      m.content = Array.isArray(b.value) ? b.value.join(', ') : String(b.value);
      if (m.key === 'student_no') {
        db.me.student_no = String(b.value);
        db.me.admission_year = Number(String(b.value).slice(0, 4));
        const y = db.memory.find((x) => x.key === 'admission_year');
        if (y)
          Object.assign(y, {
            value: db.me.admission_year,
            content: `입학년도 ${db.me.admission_year}`,
            updated_at: iso(),
          });
      }
    } else {
      if (!b.content?.trim()) return apiError(422, 'validation_error', '내용을 입력해 주세요.');
      m.content = b.content.trim();
    }
    m.source = 'user_edit';
    m.updated_at = iso();
    return HttpResponse.json(m);
  }),
  http.delete(u('/memory/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request);
    if (g) return g;
    const m = db.memory.find((x) => x.memory_id === Number(params.id));
    if (!m) return apiError(404, 'not_found', '기억을 찾을 수 없어요.');
    if (!m.deletable) return apiError(403, 'forbidden', '학번은 지울 수 없어요. 고치기만 할 수 있어요.');
    db.memory = db.memory.filter((x) => x !== m);
    return new HttpResponse(null, { status: 204 });
  }),

  /* ───────── 관리자 ───────── */
  http.get(u('/admin/reports'), async ({ request }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const sp = new URL(request.url).searchParams;
    const status = sp.get('status');
    const kind = sp.get('kind');
    return HttpResponse.json({
      items: db.adminReports.filter((r) => (!status || r.status === status) && (!kind || r.kind === kind)),
    });
  }),
  http.patch(u('/admin/reports/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const r = db.adminReports.find((x) => x.report_id === Number(params.id));
    if (!r) return apiError(404, 'not_found', '신고를 찾을 수 없어요.');
    const b = (await request.json()) as S['AdminReportPatch'];
    Object.assign(r, {
      status: 'resolved',
      resolution: b.resolution,
      admin_note: b.admin_note ?? null,
      resolved_at: iso(),
    });
    const mine = db.myReports.find((x) => x.report_id === r.report_id);
    if (mine)
      Object.assign(mine, {
        status: 'resolved',
        resolution: b.resolution,
        admin_note: b.admin_note ?? null,
        resolved_at: r.resolved_at,
      });
    return HttpResponse.json(r);
  }),
  http.get(u('/admin/notices'), async ({ request }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const q = (new URL(request.url).searchParams.get('q') ?? '').trim();
    const t = now();
    const all = db.adminNotices;
    const time = (s: string | null) => (s ? new Date(s).getTime() : NaN);
    return HttpResponse.json({
      items: all.filter((n) => !q || n.title.includes(q)).slice(0, 30),
      current: all.filter((n) => time(n.must_from) <= t && t <= time(n.must_to)),
      scheduled: all.filter((n) => time(n.must_from) > t),
      past: all.filter((n) => time(n.must_to) < t),
    });
  }),
  http.put(u('/admin/must-know/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const n = db.adminNotices.find((x) => x.notice_id === Number(params.id));
    if (!n) return apiError(404, 'not_found', '공지를 찾을 수 없어요.');
    const b = (await request.json()) as S['MustKnowPut'];
    if (b.must_from >= b.must_to) return apiError(422, 'validation_error', '노출 끝이 시작보다 뒤여야 해요.');
    n.must_from = b.must_from;
    n.must_to = b.must_to;
    const t = now();
    db.mustKnow = db.adminNotices
      .filter(
        (x) =>
          x.must_from &&
          x.must_to &&
          new Date(x.must_from).getTime() <= t &&
          t <= new Date(x.must_to).getTime(),
      )
      .map(({ notice_id, title, summary, deadline, url }) => ({ notice_id, title, summary, deadline, url }))
      .slice(0, 5);
    return HttpResponse.json({ ok: true });
  }),
  http.delete(u('/admin/must-know/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const n = db.adminNotices.find((x) => x.notice_id === Number(params.id));
    if (!n) return apiError(404, 'not_found', '공지를 찾을 수 없어요.');
    n.must_from = null;
    n.must_to = null;
    db.mustKnow = db.mustKnow.filter((x) => x.notice_id !== n.notice_id);
    return HttpResponse.json({ ok: true });
  }),
  http.get(u('/admin/postings'), async ({ request }) => {
    await wait();
    return guard(request, { admin: true }) ?? HttpResponse.json({ items: db.postings });
  }),
  http.patch(u('/admin/postings/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const p = db.postings.find((x) => x.posting_id === Number(params.id));
    if (!p) return apiError(404, 'not_found', '공고를 찾을 수 없어요.');
    const b = (await request.json()) as S['AdminPostingPatch'];
    for (const [k, v] of Object.entries(b)) if (v !== undefined) (p as Record<string, unknown>)[k] = v;
    return HttpResponse.json(p);
  }),
  http.get(u('/admin/links'), async ({ request }) => {
    await wait();
    return guard(request, { admin: true }) ?? HttpResponse.json({ items: db.links });
  }),
  http.post(u('/admin/links'), async ({ request }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const b = (await request.json()) as S['LinkCreate'];
    if (!/^https?:\/\//.test(b.url))
      return apiError(422, 'validation_error', '주소는 http(s)://로 시작해야 해요.');
    const l: S['LinkOut'] = {
      link_id: nextId(),
      name: b.name,
      url: b.url,
      is_alive: null,
      last_checked_at: null,
      sort_order: b.sort_order ?? db.links.length + 1,
    };
    db.links.push(l);
    return HttpResponse.json(l, { status: 201 });
  }),
  http.patch(u('/admin/links/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const l = db.links.find((x) => x.link_id === Number(params.id));
    if (!l) return apiError(404, 'not_found', '링크를 찾을 수 없어요.');
    const b = (await request.json()) as S['LinkPatch'];
    if (b.name != null) l.name = b.name;
    if (b.url != null) l.url = b.url;
    if (b.sort_order != null) l.sort_order = b.sort_order;
    return HttpResponse.json(l);
  }),
  http.delete(u('/admin/links/:id'), async ({ request, params }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    db.links = db.links.filter((x) => x.link_id !== Number(params.id));
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(u('/admin/metrics'), async ({ request }) => {
    await wait();
    return guard(request, { admin: true }) ?? HttpResponse.json(db.metrics);
  }),
  http.post(u('/admin/metrics/samples'), async ({ request }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const b = (await request.json()) as S['MetricSampleIn'];
    const m = db.metrics.metrics.find((x) => x.id === b.metric_id);
    if (!m) return apiError(404, 'not_found', '지표를 찾을 수 없어요.');
    m.series = [
      ...m.series.filter((p) => p.period !== b.period),
      {
        period: b.period,
        value: b.value,
        sample: b.sample_size,
        evaluator: b.evaluator,
        note: b.note ?? null,
      },
    ].sort((a, c) => a.period.localeCompare(c.period));
    m.latest = m.series.at(-1)?.value ?? null;
    m.below_target = belowTarget(m.direction, m.latest, m.target);
    return HttpResponse.json({ ok: true }, { status: 201 });
  }),
  http.post(u('/admin/metrics/notes'), async ({ request }) => {
    await wait();
    const g = guard(request, { admin: true });
    if (g) return g;
    const b = (await request.json()) as S['MetricNoteIn'];
    const m = db.metrics.metrics.find((x) => x.id === b.metric_id);
    if (!m) return apiError(404, 'not_found', '지표를 찾을 수 없어요.');
    m.improvement_notes = [...(m.improvement_notes ?? []), b.note];
    return HttpResponse.json({ ok: true }, { status: 201 });
  }),
  http.get(u('/health'), () => HttpResponse.json({ status: 'ok', db: 'ok', version: 'mock' })),
];

export { displayState };
