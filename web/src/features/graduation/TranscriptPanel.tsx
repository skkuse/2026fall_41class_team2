import { ExternalLink as ExternalIcon, Plus, Trash2 } from 'lucide-react';
import { useEffect, useId, useMemo, useState } from 'react';
import { useBlocker } from 'react-router';
import { errorMessage, isApiError } from '@/api/errors';
import { useGradMeta, useMe, useSaveTranscript, useTranscript } from '@/api/queries';
import type { GradArea, GradCourse, GradMeta, Transcript, TranscriptRecordIn } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button, IconButton } from '@/components/Button';
import { ConfirmDialog } from '@/components/Dialog';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { Tabs } from '@/components/Tabs';
import { cn } from '@/lib/cn';

export type CourseRow = {
  key: string;
  course_code: string;
  course_name: string;
  credit: string;
  semester: string;
  area: string;
};

type Draft = {
  courses: CourseRow[];
  areaCredits: Record<string, string>;
  evaluations: Record<string, boolean>;
};

let rowSeq = 0;
const newKey = () => `r${++rowSeq}`;
const SEMESTER_RE = /^\d{4}-[12]$/;

export function draftFromTranscript(t: Transcript, meta: GradMeta): Draft {
  const courses: CourseRow[] = [];
  const areaCredits: Record<string, string> = {};
  for (const r of t.records) {
    if (r.course_code || r.course_name) {
      courses.push({
        key: newKey(),
        course_code: r.course_code ?? '',
        course_name: r.course_name ?? '',
        credit: String(r.credit),
        semester: r.semester ?? '',
        area: r.area,
      });
    } else {
      areaCredits[r.area] = String(Number(areaCredits[r.area] ?? 0) + r.credit);
    }
  }
  const evaluations: Record<string, boolean> = {};
  for (const e of meta.evaluations ?? []) if (e.self_report) evaluations[e.id] = !!t.evaluations[e.id]?.done;
  return { courses, areaCredits, evaluations };
}

function normalize(d: Draft) {
  return JSON.stringify({
    c: d.courses.map(({ key: _k, ...rest }) => rest),
    a: Object.fromEntries(Object.entries(d.areaCredits).filter(([, v]) => v !== '' && Number(v) !== 0)),
    e: d.evaluations,
  });
}

export function validateDraft(d: Draft): { records: TranscriptRecordIn[]; errors: string[] } {
  const errors: string[] = [];
  const records: TranscriptRecordIn[] = [];
  const seen = new Set<string>();
  d.courses.forEach((c, i) => {
    const n = i + 1;
    const credit = Number(c.credit);
    if (!c.course_code.trim() && !c.course_name.trim())
      errors.push(`${n}번째 과목: 과목 코드나 과목명을 입력해 주세요`);
    if (!c.credit || !Number.isFinite(credit) || credit <= 0 || credit > 150)
      errors.push(`${n}번째 과목: 학점을 확인해 주세요`);
    if (c.semester && !SEMESTER_RE.test(c.semester))
      errors.push(`${n}번째 과목: 이수 학기는 2025-1처럼 적어 주세요`);
    if (!c.area) errors.push(`${n}번째 과목: 인정 영역을 골라 주세요`);
    const code = c.course_code.trim().toUpperCase();
    if (code) {
      if (seen.has(code)) errors.push(`${code}: 같은 과목 코드가 두 번 있어요`);
      seen.add(code);
    }
    records.push({
      course_code: code || null,
      course_name: c.course_name.trim() || null,
      credit,
      semester: c.semester || null,
      area: c.area,
    });
  });
  for (const [area, v] of Object.entries(d.areaCredits)) {
    if (v === '') continue;
    const credit = Number(v);
    if (!Number.isFinite(credit) || credit < 0 || credit > 150) {
      errors.push('영역별 학점은 0~150 사이 숫자로 적어 주세요');
      continue;
    }
    if (credit > 0) records.push({ course_code: null, course_name: null, credit, semester: null, area });
  }
  return { records, errors };
}

/** 영역별 합계(입력 중 실시간). 입력하지 않는 영역(총계 등)은 같은 묶음(group)의 합, 'total'이면 전체 합. */
export function computeSums(d: Draft, areas: GradArea[]): Record<string, number> {
  const sums: Record<string, number> = {};
  const add = (a: string, v: number) => (sums[a] = (sums[a] ?? 0) + (Number.isFinite(v) ? v : 0));
  d.courses.forEach((c) => c.area && add(c.area, Number(c.credit) || 0));
  Object.entries(d.areaCredits).forEach(([a, v]) => add(a, Number(v) || 0));
  const inputIds = new Set(areas.filter((a) => a.input).map((a) => a.id));
  const total = Object.entries(sums).reduce((s, [a, v]) => (inputIds.has(a) ? s + v : s), 0);
  for (const a of areas) {
    if (a.input) continue;
    if (a.group === 'total' || /^(grad|total)/i.test(a.id)) sums[a.id] = total;
    else
      sums[a.id] = areas
        .filter((x) => x.input && x.group === a.group)
        .reduce((s, x) => s + (sums[x.id] ?? 0), 0);
  }
  return sums;
}

function CourseCodeInput({
  value,
  courses,
  onChange,
  onPick,
  label,
}: {
  value: string;
  courses: GradCourse[];
  onChange: (v: string) => void;
  onPick: (c: GradCourse) => void;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const q = value.trim().toLowerCase();
  const matches = useMemo(
    () =>
      q
        ? courses
            .filter((c) => c.code.toLowerCase().includes(q) || c.name.toLowerCase().includes(q))
            .slice(0, 8)
        : [],
    [q, courses],
  );
  const show = open && matches.length > 0;
  return (
    <div className="relative">
      <input
        aria-label={label}
        role="combobox"
        aria-expanded={show}
        aria-controls={listId}
        aria-autocomplete="list"
        value={value}
        placeholder="SWE2001"
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (!show) return;
          if (e.key === 'ArrowDown') {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, matches.length - 1));
          } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === 'Enter') {
            e.preventDefault();
            onPick(matches[active]);
            setOpen(false);
          } else if (e.key === 'Escape') setOpen(false);
        }}
        className="field tabular h-8 px-2 text-sub uppercase"
      />
      {show && (
        <ul
          id={listId}
          role="listbox"
          className="absolute top-9 left-0 z-20 max-h-64 w-72 overflow-y-auto rounded-card border border-line bg-paper p-1 shadow-panel"
        >
          {matches.map((c, i) => (
            <li
              key={c.code}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                onPick(c);
                setOpen(false);
              }}
              onMouseEnter={() => setActive(i)}
              className={cn(
                'flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sub',
                i === active && 'bg-green-50',
              )}
            >
              <span className="tabular font-semibold">{c.code}</span>
              <span className="flex-1 truncate">{c.name}</span>
              <span className="tabular text-cap text-ink">{c.credit}학점</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function TranscriptEditor({ meta, transcript }: { meta: GradMeta; transcript: Transcript }) {
  const save = useSaveTranscript();
  const initial = useMemo(() => draftFromTranscript(transcript, meta), [transcript, meta]);
  const [draft, setDraft] = useState<Draft>(initial);
  const [tab, setTab] = useState<'course' | 'area'>(meta.roadmap_supported ? 'course' : 'area');
  const [errors, setErrors] = useState<string[]>([]);
  const areas = meta.areas ?? [];
  const inputAreas = areas.filter((a) => a.input);
  const dirty = normalize(draft) !== normalize(initial);
  const sums = computeSums(draft, areas);
  const evals = (meta.evaluations ?? []).filter((e) => e.self_report);

  // 저장 전에 떠나면 확인 (README 12.4)
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [dirty]);

  const updateCourse = (key: string, patch: Partial<CourseRow>) =>
    setDraft((d) => ({ ...d, courses: d.courses.map((c) => (c.key === key ? { ...c, ...patch } : c)) }));

  const onSave = () => {
    const { records, errors: errs } = validateDraft(draft);
    setErrors(errs);
    if (errs.length) return;
    save.mutate(
      {
        records,
        evaluations: Object.fromEntries(Object.entries(draft.evaluations).map(([k, v]) => [k, { done: v }])),
      },
      {
        onError: (e) => {
          const details = isApiError(e) && e.details ? Object.values(e.details).map(String) : [];
          setErrors([errorMessage(e), ...details]);
        },
      },
    );
  };

  return (
    <div className="flex flex-col gap-4">
      <Tabs
        label="입력 방식"
        value={tab}
        onChange={setTab}
        items={[
          {
            id: 'course',
            label: '과목으로 입력',
            count: draft.courses.length,
            disabled: !meta.roadmap_supported,
          },
          { id: 'area', label: '영역별 학점으로 입력' },
        ]}
      />
      {!meta.roadmap_supported && (
        <p className="text-cap text-ink">
          {meta.admission_year}학번은 과목 자료가 없어 영역 단위로만 입력해요.
        </p>
      )}
      {tab === 'course' ? (
        <div className="flex flex-col gap-2">
          {draft.courses.length === 0 ? (
            <p className="rounded-card bg-cream/60 px-4 py-6 text-center text-sub text-ink">
              아직 입력한 과목이 없어요. 과목 코드를 입력하면 과목명·학점·영역을 채워 드려요.
            </p>
          ) : (
            <ul aria-label="과목 목록" className="flex flex-col">
              {draft.courses.map((c, i) => (
                <li
                  key={c.key}
                  data-testid="course-row"
                  className="grid grid-cols-[104px_minmax(0,1fr)_64px_32px] gap-x-2 gap-y-1.5 border-t border-line py-2"
                >
                  <CourseCodeInput
                    label={`${i + 1}번째 과목 코드`}
                    value={c.course_code}
                    courses={meta.courses ?? []}
                    onChange={(v) => updateCourse(c.key, { course_code: v })}
                    onPick={(m) =>
                      updateCourse(c.key, {
                        course_code: m.code,
                        course_name: m.name,
                        credit: String(m.credit),
                        area: inputAreas.some((a) => a.id === m.area) ? m.area : c.area,
                      })
                    }
                  />
                  <input
                    aria-label={`${i + 1}번째 과목명`}
                    placeholder="과목명"
                    className="field h-8 px-2 text-sub"
                    value={c.course_name}
                    onChange={(e) => updateCourse(c.key, { course_name: e.target.value })}
                  />
                  <span className="relative">
                    <input
                      aria-label={`${i + 1}번째 학점`}
                      type="number"
                      min={0.5}
                      step={0.5}
                      className="field tabular h-8 pr-6 pl-2 text-sub"
                      value={c.credit}
                      onChange={(e) => updateCourse(c.key, { credit: e.target.value })}
                    />
                    <span
                      aria-hidden
                      className="pointer-events-none absolute top-1/2 right-2 -translate-y-1/2 text-cap text-ink"
                    >
                      학점
                    </span>
                  </span>
                  <IconButton
                    label={`${i + 1}번째 과목 지우기`}
                    onClick={() =>
                      setDraft((d) => ({ ...d, courses: d.courses.filter((x) => x.key !== c.key) }))
                    }
                  >
                    <Trash2 className="size-4" />
                  </IconButton>
                  <input
                    aria-label={`${i + 1}번째 이수 학기`}
                    placeholder="이수 학기 2025-1"
                    className="field tabular h-8 px-2 text-sub"
                    value={c.semester}
                    onChange={(e) => updateCourse(c.key, { semester: e.target.value.trim() })}
                  />
                  <select
                    aria-label={`${i + 1}번째 인정 영역`}
                    className="field col-span-2 h-8 px-2 text-sub"
                    value={c.area}
                    onChange={(e) => updateCourse(c.key, { area: e.target.value })}
                  >
                    <option value="">인정 영역 선택</option>
                    {inputAreas.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </li>
              ))}
            </ul>
          )}
          <Button
            size="sm"
            variant="ghost"
            className="self-start"
            icon={<Plus className="size-3.5" />}
            onClick={() =>
              setDraft((d) => ({
                ...d,
                courses: [
                  ...d.courses,
                  { key: newKey(), course_code: '', course_name: '', credit: '', semester: '', area: '' },
                ],
              }))
            }
          >
            과목 추가
          </Button>
        </div>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {inputAreas.map((a) => (
            <li key={a.id} className="flex items-center gap-3">
              <label htmlFor={`area-${a.id}`} className="flex-1 text-sub">
                {a.name}
                <span className="ml-1 text-cap text-ink">기준 {a.required_credit}</span>
              </label>
              <input
                id={`area-${a.id}`}
                type="number"
                min={0}
                step={0.5}
                className="field tabular h-8 w-24 px-2 text-sub"
                value={draft.areaCredits[a.id] ?? ''}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, areaCredits: { ...d.areaCredits, [a.id]: e.target.value } }))
                }
              />
              <span className="text-cap text-ink">학점</span>
            </li>
          ))}
        </ul>
      )}

      <section aria-label="영역별 합계" className="rounded-card border border-line bg-cream/50 p-3">
        <h3 className="mb-2 text-sub font-semibold">영역별 합계</h3>
        <table className="w-full text-sub">
          <thead className="sr-only">
            <tr>
              <th>영역</th>
              <th>입력</th>
              <th>기준</th>
            </tr>
          </thead>
          <tbody>
            {areas.map((a) => {
              const v = sums[a.id] ?? 0;
              return (
                <tr key={a.id} className={cn(!a.input && 'font-semibold')}>
                  <td className="py-0.5">{a.name}</td>
                  <td className="tabular py-0.5 text-right">
                    <span className={v >= a.required_credit ? 'text-green' : 'text-green-dk'}>{v}</span>
                    <span className="text-ink"> / {a.required_credit}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      {evals.length > 0 && (
        <fieldset className="flex flex-col gap-1.5">
          <legend className="mb-1 text-sub font-semibold">졸업 평가 항목</legend>
          {evals.map((e) => (
            <label key={e.id} className="flex items-start gap-2 text-sub">
              <input
                type="checkbox"
                className="mt-0.5 size-4"
                checked={!!draft.evaluations[e.id]}
                onChange={(ev) =>
                  setDraft((d) => ({ ...d, evaluations: { ...d.evaluations, [e.id]: ev.target.checked } }))
                }
              />
              <span>
                {e.name} 수행했어요
                {e.detail && <span className="block text-cap text-ink">{e.detail}</span>}
              </span>
            </label>
          ))}
          <p className="text-cap text-ink">학교 확인이 필요한 항목은 진단에 ‘학과 확인 필요’가 붙어요.</p>
        </fieldset>
      )}

      {errors.length > 0 && (
        <ul role="alert" className="rounded-card bg-coral-50 px-4 py-3 text-sub text-coral-ink">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <div className="flex items-center gap-2">
        {dirty && <Badge tone="amber">저장하지 않은 변경</Badge>}
        <Button
          variant="primary"
          className="ml-auto"
          disabled={!dirty}
          loading={save.isPending}
          onClick={onSave}
        >
          저장
        </Button>
      </div>
      <p className="text-cap text-ink">‘저장’한 값만 진단에 써요. 채팅에서는 과목 정정만 할 수 있어요.</p>

      <ConfirmDialog
        open={blocker.state === 'blocked'}
        title="저장하지 않고 나갈까요?"
        description="이수 내역에 저장하지 않은 변경이 있어요."
        confirmLabel="나가기"
        cancelLabel="머무르기"
        danger
        onCancel={() => blocker.reset?.()}
        onConfirm={() => blocker.proceed?.()}
      />
    </div>
  );
}

/** 왼쪽 "이수 내역" (README 3.6, 12.4). */
export function TranscriptPanel() {
  const meta = useGradMeta();
  const transcript = useTranscript();
  const { data: me } = useMe();

  const loading = meta.isPending || (meta.data?.supported && transcript.isPending);
  const year = meta.data?.admission_year ?? me?.admission_year;

  return (
    <Panel
      id="transcript"
      title="이수 내역"
      meta={year ? `${year}학번` : undefined}
      actions={
        meta.data?.sources?.length ? (
          <span className="flex flex-wrap gap-2">
            {meta.data.sources.map((s) => (
              <ExternalLink
                key={s.url}
                href={s.url}
                className="flex items-center gap-1 text-cap text-green hover:underline"
              >
                {s.name} <ExternalIcon className="size-3" aria-hidden />
              </ExternalLink>
            ))}
          </span>
        ) : null
      }
    >
      {loading ? (
        <SkeletonRows rows={6} label="이수 내역 불러오는 중" />
      ) : meta.isError ? (
        <ErrorState message={meta.error.message} onRetry={() => void meta.refetch()} />
      ) : !meta.data.supported ? (
        <EmptyState
          title={year ? `아직 ${year}학번 졸업 규정이 준비되지 않았어요` : '아직 지원하지 않는 학번이에요'}
          description="2016~2026학번은 학점 진단, 2021~2026학번은 로드맵까지 지원해요."
        />
      ) : transcript.isError ? (
        <ErrorState message={transcript.error.message} onRetry={() => void transcript.refetch()} />
      ) : transcript.data ? (
        <TranscriptEditor
          key={transcript.data.updated_at ?? 'new'}
          meta={meta.data}
          transcript={transcript.data}
        />
      ) : null}
    </Panel>
  );
}
