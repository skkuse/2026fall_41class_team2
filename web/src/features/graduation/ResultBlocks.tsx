import { AlertTriangle, CheckCircle2, ChevronDown, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { isApiError } from '@/api/errors';
import { useGradMeta, useVerifyRoadmap } from '@/api/queries';
import type { ClaimCheck, Diagnosis, GradMeta, InfeasibleData, Roadmap, RoadmapCourse } from '@/api/types';
import { Badge, CheckBadge } from '@/components/Badge';
import { Spinner } from '@/components/Spinner';
import { cn } from '@/lib/cn';
import { formatSemester } from '@/lib/time';
import { VIOLATION_LABEL } from '@/lib/labels';

/* ───────── 공통 ───────── */

function areaGroupColor(group: string | undefined): string {
  if (!group) return 'bg-ink';
  if (/major|전공/.test(group)) return 'bg-green';
  if (/liberal|교양|lib/.test(group)) return 'bg-amber';
  if (/ds|DS/.test(group)) return 'bg-coral';
  return 'bg-ink';
}

function useAreaLookup() {
  const meta = useGradMeta();
  const areas = meta.data?.areas ?? [];
  return {
    meta: meta.data as GradMeta | undefined,
    name: (id: string) => areas.find((a) => a.id === id)?.name ?? id,
    group: (id: string) => areas.find((a) => a.id === id)?.group,
    course: (code: string) => meta.data?.courses?.find((c) => c.code === code),
  };
}

function Bar({ value, max }: { value: number; max: number }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 100;
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-badge bg-green-50" aria-hidden>
      <div className="h-full rounded-badge bg-amber" style={{ width: `${pct}%` }} />
    </div>
  );
}

/* ───────── ① 진단 ───────── */

export function DiagnosisBlock({ d }: { d: Diagnosis }) {
  return (
    <section
      aria-label="진단 결과"
      className="flex flex-col gap-3 rounded-card border border-line bg-cream/40 p-3"
    >
      <div className="flex items-center gap-2">
        <h4 className="text-sub font-semibold">영역별 남은 학점</h4>
        <span className="tabular ml-auto text-cap text-ink">
          총 {d.total_earned} / {d.total_required}학점
        </span>
        {d.graduation_ready ? (
          <Badge tone="done">졸업 요건 충족</Badge>
        ) : (
          <Badge tone="neutral">진행 중</Badge>
        )}
      </div>
      <table className="w-full text-sub">
        <thead className="text-cap text-ink">
          <tr>
            <th className="py-1 text-left font-semibold">영역</th>
            <th className="w-12 py-1 text-right font-semibold">기준</th>
            <th className="w-12 py-1 text-right font-semibold">취득</th>
            <th className="w-20 py-1 text-right font-semibold">남음</th>
          </tr>
        </thead>
        <tbody>
          {d.areas.map((a) => (
            <tr key={a.area} className="border-t border-line align-top">
              <td className="py-1.5 pr-2">
                <span className="font-semibold">{a.name}</span>
                {a.condition && (
                  <span
                    className={cn(
                      'block text-cap',
                      a.condition_met === false ? 'text-coral-ink' : 'text-ink',
                    )}
                  >
                    {a.condition}
                  </span>
                )}
                <div className="mt-1">
                  <Bar value={a.earned} max={a.required} />
                </div>
              </td>
              <td className="tabular py-1.5 text-right text-ink">{a.required}</td>
              <td className="tabular py-1.5 text-right">{a.earned}</td>
              <td className="py-1.5 text-right">
                <span className="inline-flex flex-col items-end gap-0.5">
                  {a.remaining === 0 ? (
                    <Badge tone="done">완료</Badge>
                  ) : (
                    <span className="tabular font-semibold text-green-dk">{a.remaining}</span>
                  )}
                  {(a.needs_check_credit ?? 0) > 0 && (
                    <CheckBadge>{a.needs_check_credit}학점 확인</CheckBadge>
                  )}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {d.required_courses.length > 0 && (
        <div>
          <h4 className="mb-1 text-sub font-semibold">필수 과목</h4>
          <ul className="flex flex-wrap gap-1.5">
            {d.required_courses.map((c) => (
              <li
                key={c.code}
                className="flex items-center gap-1 rounded-badge border border-line bg-paper py-0.5 pr-1 pl-2 text-cap"
              >
                <span className="tabular font-semibold">{c.code}</span> {c.name}
                {c.status === 'done' && <Badge tone="done">이수</Badge>}
                {c.status === 'missing' && <Badge tone="overdue">미이수</Badge>}
                {c.status === 'unknown' && <CheckBadge />}
              </li>
            ))}
          </ul>
        </div>
      )}
      {d.evaluations.length > 0 && (
        <div>
          <h4 className="mb-1 text-sub font-semibold">졸업 평가 항목</h4>
          <ul className="flex flex-col gap-1">
            {d.evaluations.map((e) => (
              <li key={e.id} className="flex items-start gap-2 text-sub">
                <span className="w-24 shrink-0 font-semibold">{e.name}</span>
                <span className="flex flex-wrap items-center gap-1">
                  {!e.applies ? (
                    <Badge tone="neutral">대상 아님</Badge>
                  ) : e.status === 'met' ? (
                    <Badge tone="done">충족</Badge>
                  ) : e.status === 'unmet' ? (
                    <Badge tone="overdue">미충족</Badge>
                  ) : (
                    <CheckBadge />
                  )}
                  {e.department_check && <CheckBadge>학과 확인 필요</CheckBadge>}
                  {e.detail && <span className="text-cap text-ink">{e.detail}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

/* ───────── ② 로드맵 ───────── */

function CourseChip({ c, groupOf }: { c: RoadmapCourse; groupOf: (id: string) => string | undefined }) {
  if (!c.code) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-badge border border-dashed border-ink/40 bg-paper px-2.5 py-1 text-cap">
        <span aria-hidden className={cn('size-2 rounded-full', areaGroupColor(groupOf(c.area)))} />
        <span className="font-semibold">{c.slot ?? c.name}</span>
        <span className="tabular text-ink">{c.credit}학점</span>
        <span className="sr-only">학점 슬롯</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-badge border border-line bg-paper px-2.5 py-1 text-cap">
      <span aria-hidden className={cn('size-2 rounded-full', areaGroupColor(groupOf(c.area)))} />
      <span className="tabular font-semibold">{c.code}</span>
      <span>{c.name}</span>
      <span className="tabular text-ink">{c.credit}학점</span>
      {c.offered === false && <CheckBadge>개설 확인</CheckBadge>}
    </span>
  );
}

type Violation = { type?: string; semester?: string | null; course?: string | null; detail?: string };

export function RoadmapBlock({ roadmap, onChange }: { roadmap: Roadmap; onChange?: (r: Roadmap) => void }) {
  const lookup = useAreaLookup();
  const verify = useVerifyRoadmap();
  const [current, setCurrent] = useState(roadmap);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ ok: boolean; violations?: Violation[]; message?: string } | null>(
    null,
  );

  const swap = (semester: string, replace: string, withCode: string) => {
    setNotice(null);
    verify.mutate(
      { plan_id: current.plan_id, changes: [{ semester, replace, with: withCode }] },
      {
        onSuccess: (r) => {
          setCurrent(r);
          onChange?.(r);
          setOpenKey(null);
          setNotice({ ok: true });
        },
        onError: (e) => {
          const violations =
            isApiError(e) && e.code === 'roadmap_invalid'
              ? ((e.details?.violations as Violation[] | undefined) ?? [])
              : undefined;
          setNotice({ ok: false, violations, message: isApiError(e) ? e.message : undefined });
        },
      },
    );
  };

  return (
    <section
      aria-label="학기별 로드맵"
      className="flex flex-col gap-3 rounded-card border border-line bg-cream/40 p-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-sub font-semibold">학기별 로드맵과 추천 과목</h4>
        <span className="text-cap text-ink">
          목표 {formatSemester(current.target_semester)} · 학기당 {current.credits_per_semester}학점
        </span>
      </div>
      <ol className="relative flex flex-col gap-4 border-l-2 border-green/20 pl-5">
        {current.semesters.map((s) => (
          <li key={s.semester} className="relative">
            <span
              aria-hidden
              className="absolute top-1 -left-[27px] size-3 rounded-full border-2 border-paper bg-green"
            />
            <div className="mb-1.5 flex items-center gap-2">
              <span className="text-sub font-semibold">{formatSemester(s.semester)}</span>
              <span className="tabular text-cap text-ink">{s.total_credit}학점</span>
            </div>
            <ul className="flex flex-wrap gap-1.5">
              {s.courses.map((c, i) => {
                const cands =
                  c.code && c.reason === 'area_fill'
                    ? (s.candidates?.[c.area] ?? []).filter((x) => x !== c.code)
                    : [];
                const key = `${s.semester}:${c.code ?? c.slot}:${i}`;
                const open = openKey === key;
                return (
                  <li key={key} className="flex flex-col gap-1">
                    <span className="flex items-center gap-1">
                      <CourseChip c={c} groupOf={lookup.group} />
                      {cands.length > 0 && (
                        <button
                          type="button"
                          aria-expanded={open}
                          onClick={() => setOpenKey(open ? null : key)}
                          className="flex h-6 items-center gap-0.5 rounded-badge px-2 text-cap font-semibold text-green hover:bg-green-50"
                        >
                          후보 {cands.length}
                          <ChevronDown
                            className={cn('size-3 transition-transform', open && 'rotate-180')}
                            aria-hidden
                          />
                        </button>
                      )}
                    </span>
                    {open && (
                      <div
                        className="flex flex-wrap items-center gap-1 rounded-card bg-paper p-2 shadow-panel"
                        role="group"
                        aria-label={`${c.name} 후보 과목`}
                      >
                        <span className="text-cap text-ink">바꿀 과목:</span>
                        {cands.map((code) => {
                          const info = lookup.course(code);
                          return (
                            <button
                              key={code}
                              type="button"
                              disabled={verify.isPending}
                              onClick={() => swap(s.semester, c.code!, code)}
                              className="flex items-center gap-1 rounded-badge border border-line px-2 py-0.5 text-cap hover:border-green hover:bg-green-50 disabled:opacity-50"
                            >
                              <span className="tabular font-semibold">{code}</span>
                              {info && <span>{info.name}</span>}
                            </button>
                          );
                        })}
                        {verify.isPending && <Spinner className="size-3 text-green" />}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </li>
        ))}
      </ol>
      {notice?.ok && (
        <p
          role="status"
          className="flex items-center gap-1.5 rounded-card bg-green-50 px-3 py-2 text-sub text-green-dk"
        >
          <CheckCircle2 className="size-4" aria-hidden /> 다시 검증했어요(위반 0건)
        </p>
      )}
      {notice && !notice.ok && (
        <div role="alert" className="rounded-card bg-coral-50 px-3 py-2 text-sub text-coral-ink">
          <p className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="size-4" aria-hidden /> 바꾼 로드맵이 검증을 통과하지 못해 저장하지
            않았어요
          </p>
          {notice.violations && notice.violations.length > 0 ? (
            <ul className="mt-1 list-disc pl-5">
              {notice.violations.map((v, i) => (
                <li key={i}>
                  {v.type && <span className="font-semibold">{VIOLATION_LABEL[v.type] ?? v.type}: </span>}
                  {v.detail}
                  {v.semester && ` (${formatSemester(v.semester)})`}
                </li>
              ))}
            </ul>
          ) : (
            notice.message && <p>{notice.message}</p>
          )}
        </div>
      )}
      {current.articles.length > 0 && (
        <p className="text-cap text-ink">근거: {current.articles.join(' · ')}</p>
      )}
    </section>
  );
}

/* ───────── ③ 졸업 불가(infeasible) ───────── */

export function InfeasibleBox({
  data,
  target,
  onQuickReply,
  disabled,
}: {
  data: InfeasibleData;
  target: string | null | undefined;
  onQuickReply: (text: string) => void;
  disabled?: boolean;
}) {
  const noCurriculum = data.conditions.includes('no_curriculum_data');
  return (
    <section
      aria-label="졸업 불가 조건"
      className="flex flex-col gap-2 rounded-card bg-coral-50 p-3 text-coral-ink"
    >
      {noCurriculum ? (
        <p className="font-semibold">
          이 학번은 과목 자료가 없어 로드맵을 만들 수 없어요. 영역별 남은 학점을 참고해 주세요.
        </p>
      ) : (
        <p className="font-semibold">
          {target ? `${formatSemester(target)}까지는` : '목표 학기까지는'} 졸업할 수 없어요.
          {data.earliest_semester && ` 가장 빠른 졸업 학기: ${formatSemester(data.earliest_semester)}`}
        </p>
      )}
      {!noCurriculum && data.conditions.length > 0 && (
        <ul className="list-disc pl-5 text-sub">
          {data.conditions.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      )}
      {!noCurriculum && (
        <div className="flex flex-wrap gap-1.5">
          {data.earliest_semester && (
            <button
              type="button"
              disabled={disabled}
              onClick={() =>
                onQuickReply(`목표 졸업 학기를 ${formatSemester(data.earliest_semester)}로 바꿔 줘`)
              }
              className="h-7 rounded-badge border border-coral/50 bg-paper px-3 text-cap font-semibold text-coral-ink hover:bg-coral-50 disabled:opacity-50"
            >
              목표를 {data.earliest_semester}로
            </button>
          )}
          <button
            type="button"
            disabled={disabled}
            onClick={() => onQuickReply('학기당 학점을 늘려서 다시 계산해 줘')}
            className="h-7 rounded-badge border border-coral/50 bg-paper px-3 text-cap font-semibold text-coral-ink hover:bg-coral-50 disabled:opacity-50"
          >
            학기당 학점 늘리기
          </button>
        </div>
      )}
    </section>
  );
}

/* ───────── 과목 정정 ───────── */

export function ClaimBlock({ claim }: { claim: ClaimCheck }) {
  const { name } = useAreaLookup();
  const tone =
    claim.verdict === 'match'
      ? 'bg-green-50 text-green-dk'
      : claim.verdict === 'mismatch'
        ? 'bg-coral-50 text-coral-ink'
        : 'bg-amber-50 text-amber-ink';
  return (
    <section
      aria-label="과목 정정 결과"
      className={cn('flex flex-col gap-1 rounded-card px-3 py-2 text-sub', tone)}
    >
      <p className="flex items-center gap-1.5 font-semibold">
        {claim.verdict === 'match' && <RefreshCw className="size-4" aria-hidden />}
        {claim.verdict === 'match' &&
          `${claim.course_code}을(를) ${name(claim.claimed_area)}(으)로 고치고 다시 진단했어요`}
        {claim.verdict === 'mismatch' &&
          `규정상 ${claim.course_code}은(는) ${name(claim.actual_area ?? '')} 영역이에요. 진단은 그대로 둡니다`}
        {claim.verdict === 'unverifiable' && `${claim.course_code}의 인정 영역은 규정만으로 판단할 수 없어요`}
      </p>
      {claim.verdict === 'unverifiable' && <CheckBadge>학과 확인 필요</CheckBadge>}
      {claim.rule_conflict && (
        <p className="text-cap">우리 규칙 데이터가 규정 원문과 달라 운영자에게 자동으로 알렸어요.</p>
      )}
    </section>
  );
}
