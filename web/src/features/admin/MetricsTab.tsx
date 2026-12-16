import { useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { useAdminMetrics, useMetricNote, useMetricSample } from '@/api/queries';
import type { LatencyRow, MetricSeries } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { Panel } from '@/components/Panel';
import { Skeleton } from '@/components/Skeleton';
import { cn } from '@/lib/cn';
import { LATENCY_GROUP_LABEL } from '@/lib/labels';
import { isoWeekPeriod } from '@/lib/time';

const DIRECTION_TEXT = { gte: '이상', lte: '이하', eq: '' } as const;

export function formatMetricValue(v: number | null | undefined, unit: string): string {
  if (v === null || v === undefined) return '—';
  const n = Number.isInteger(v) ? String(v) : v.toFixed(unit === '점' ? 2 : 1);
  return `${n}${unit}`;
}

function MetricTooltip({
  active,
  payload,
  unit,
}: {
  active?: boolean;
  payload?: { payload: MetricSeries['series'][number] }[];
  unit: string;
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-control border border-line bg-paper px-2.5 py-1.5 text-cap shadow-panel">
      <p className="font-semibold text-green-dk">{p.period}</p>
      <p className="tabular text-green-dk">{formatMetricValue(p.value, unit)}</p>
      {p.sample != null && <p className="text-ink">표본 {p.sample}</p>}
      {p.evaluator && <p className="text-ink">평가자 {p.evaluator}</p>}
    </div>
  );
}

function NoteForm({ m }: { m: MetricSeries }) {
  const note = useMetricNote();
  const [text, setText] = useState('');
  return (
    <form
      className="flex gap-1.5"
      onSubmit={(e) => {
        e.preventDefault();
        if (!text.trim()) return;
        note.mutate(
          { metric_id: m.id, note: text.trim() },
          {
            onSuccess: () => (setText(''), toast.success('개선 과제로 등록했어요')),
            onError: (e2) => toast.error(errorMessage(e2)),
          },
        );
      }}
    >
      <input
        aria-label={`${m.id} 개선 과제 메모`}
        placeholder="개선 과제 메모"
        maxLength={500}
        className="field h-7 px-2 text-cap"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <Button type="submit" size="sm" variant="secondary" disabled={!text.trim()} loading={note.isPending}>
        등록
      </Button>
    </form>
  );
}

/** 지표 카드: 제목, 최신 값(크게), 목표(작게), 선 그래프 + 목표선(호박색 점선), 미달이면 coral 테두리 + "미달" 배지 (README 12.4). */
function MetricCard({ m }: { m: MetricSeries }) {
  const last = m.series.at(-1);
  const values = m.series.map((s) => s.value);
  const lo = Math.min(m.target, ...values);
  const hi = Math.max(m.target, ...values);
  const pad = (hi - lo) * 0.15 || Math.max(1, Math.abs(hi) * 0.1);
  return (
    <article
      aria-label={`${m.id} ${m.name}`}
      className={cn(
        'flex flex-col gap-2 rounded-card border bg-paper p-4 shadow-panel',
        m.below_target ? 'border-2 border-coral' : 'border-line',
      )}
    >
      <header className="flex items-start gap-2">
        <h3 className="flex-1 text-sub font-semibold text-green-dk">
          {m.id} {m.name}
        </h3>
        {m.below_target && <Badge tone="coral">미달</Badge>}
      </header>
      <div className="flex items-baseline gap-2">
        <span className="tabular text-metric font-semibold text-green-dk">
          {formatMetricValue(m.latest, m.unit)}
        </span>
        <span className="tabular text-cap text-ink">
          목표 {formatMetricValue(m.target, m.unit)} {DIRECTION_TEXT[m.direction]}
        </span>
      </div>
      <div className="h-24" aria-hidden={m.series.length === 0}>
        {m.series.length === 0 ? (
          <p className="flex h-full items-center justify-center text-cap text-ink">아직 값이 없어요</p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={m.series} margin={{ top: 6, right: 6, bottom: 0, left: -28 }}>
              <CartesianGrid vertical={false} stroke="var(--color-grid)" />
              <XAxis dataKey="period" hide />
              <YAxis
                domain={[lo - pad, hi + pad]}
                tick={{ fontSize: 10, fill: 'var(--color-ink)' }}
                tickLine={false}
                axisLine={false}
                tickCount={3}
                tickFormatter={(v: number) =>
                  Math.abs(v) >= 100 ? v.toFixed(0) : String(Math.round(v * 10) / 10)
                }
              />
              <ReferenceLine
                y={m.target}
                stroke="var(--color-amber)"
                strokeDasharray="4 3"
                strokeWidth={1.5}
                ifOverflow="extendDomain"
              />
              <Tooltip content={<MetricTooltip unit={m.unit} />} cursor={{ stroke: 'var(--color-line)' }} />
              <Line
                type="linear"
                dataKey="value"
                stroke="var(--color-green)"
                strokeWidth={2}
                dot={{ r: 2, fill: 'var(--color-green)', strokeWidth: 0 }}
                activeDot={{ r: 4, stroke: 'var(--color-paper)', strokeWidth: 2 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
      {m.sampled && (
        <p className="text-cap text-ink">
          {last
            ? `측정 ${last.period} · 표본 ${last.sample ?? '—'} · 평가자 ${last.evaluator ?? '—'}`
            : '표본 평가 결과를 아직 입력하지 않았어요'}
        </p>
      )}
      {(m.improvement_notes?.length ?? 0) > 0 && (
        <ul className="flex flex-col gap-0.5 text-cap text-amber-ink">
          {m.improvement_notes!.map((n, i) => (
            <li key={i} className="rounded-md bg-amber-50 px-2 py-1">
              개선 과제: {n}
            </li>
          ))}
        </ul>
      )}
      {m.below_target && <NoteForm m={m} />}
    </article>
  );
}

function LatencyTable({ rows }: { rows: LatencyRow[] }) {
  return (
    <Panel title="응답 시간 P95">
      {rows.length === 0 ? (
        <p className="text-sub text-ink">아직 기록이 없어요.</p>
      ) : (
        <table className="w-full max-w-xl text-sub">
          <thead className="text-cap text-ink">
            <tr>
              <th className="py-1 text-left font-semibold">구간</th>
              <th className="py-1 text-right font-semibold">P95</th>
              <th className="py-1 text-right font-semibold">요청 수</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.group} className="border-t border-line">
                <td className="py-1.5">{LATENCY_GROUP_LABEL[r.group] ?? r.group}</td>
                <td className="tabular py-1.5 text-right font-semibold">
                  {r.p95_ms == null
                    ? '—'
                    : r.p95_ms >= 1000
                      ? `${(r.p95_ms / 1000).toFixed(2)}초`
                      : `${Math.round(r.p95_ms)}ms`}
                </td>
                <td className="tabular py-1.5 text-right text-ink">{r.count.toLocaleString('ko-KR')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

function SampleForm({ metrics }: { metrics: MetricSeries[] }) {
  const sample = useMetricSample();
  const sampled = metrics.filter((m) => m.sampled);
  const [f, setF] = useState({
    metric_id: sampled[0]?.id ?? '',
    period: isoWeekPeriod(),
    value: '',
    sample_size: '',
    evaluator: '',
    note: '',
  });
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) =>
    setF((v) => ({ ...v, [k]: e.target.value }));
  const valid =
    f.metric_id &&
    /^\d{4}-W\d{2}$/.test(f.period) &&
    f.value !== '' &&
    Number(f.sample_size) >= 1 &&
    f.evaluator.trim().length > 0;
  if (sampled.length === 0) return null;
  return (
    <Panel title="표본 평가 결과 입력">
      <form
        className="grid grid-cols-2 gap-3 md:grid-cols-6"
        onSubmit={(e) => {
          e.preventDefault();
          if (!valid) return;
          sample.mutate(
            {
              metric_id: f.metric_id,
              period: f.period,
              value: Number(f.value),
              sample_size: Number(f.sample_size),
              evaluator: f.evaluator.trim(),
              note: f.note.trim() || null,
            },
            {
              onSuccess: () => (
                toast.success('표본 평가 결과를 입력했어요'),
                setF((v) => ({ ...v, value: '', sample_size: '', note: '' }))
              ),
              onError: (e2) => toast.error(errorMessage(e2)),
            },
          );
        }}
      >
        <label className="flex flex-col gap-1 text-cap font-semibold">
          지표
          <select className="field font-normal" value={f.metric_id} onChange={set('metric_id')}>
            {sampled.map((m) => (
              <option key={m.id} value={m.id}>
                {m.id} {m.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-cap font-semibold">
          기간(주)
          <input
            className="field tabular font-normal"
            placeholder="2026-W46"
            value={f.period}
            onChange={set('period')}
          />
        </label>
        <label className="flex flex-col gap-1 text-cap font-semibold">
          값
          <input
            type="number"
            step="any"
            className="field tabular font-normal"
            value={f.value}
            onChange={set('value')}
          />
        </label>
        <label className="flex flex-col gap-1 text-cap font-semibold">
          표본 수
          <input
            type="number"
            min={1}
            className="field tabular font-normal"
            value={f.sample_size}
            onChange={set('sample_size')}
          />
        </label>
        <label className="flex flex-col gap-1 text-cap font-semibold">
          평가자
          <input
            maxLength={40}
            className="field font-normal"
            placeholder="운영자"
            value={f.evaluator}
            onChange={set('evaluator')}
          />
        </label>
        <label className="flex flex-col gap-1 text-cap font-semibold">
          메모(최솟값·최댓값 등)
          <input maxLength={500} className="field font-normal" value={f.note} onChange={set('note')} />
        </label>
        <div className="col-span-2 flex justify-end md:col-span-6">
          <Button type="submit" variant="primary" disabled={!valid} loading={sample.isPending}>
            입력
          </Button>
        </div>
      </form>
    </Panel>
  );
}

/** 지표 탭: P95 표 + 지표별 작은 선 그래프 카드(4열) + 표본 입력 폼 (README 3.11-5, 12.4). */
export default function MetricsTab() {
  const q = useAdminMetrics(12);
  if (q.isPending)
    return (
      <div role="status" aria-label="지표 불러오는 중" className="flex flex-col gap-4">
        <Skeleton className="h-40 rounded-panel" />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-48 rounded-card" />
          ))}
        </div>
      </div>
    );
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />;
  const below = q.data.metrics.filter((m) => m.below_target).length;
  return (
    <div className="flex flex-col gap-4">
      <LatencyTable rows={q.data.latency} />
      {q.data.metrics.length === 0 ? (
        <Panel>
          <EmptyState title="아직 계산된 지표가 없어요" />
        </Panel>
      ) : (
        <section aria-label="지표" className="flex flex-col gap-2">
          <p className="text-sub text-ink">
            최근 12주 · 지표 {q.data.metrics.length}개 중{' '}
            <span className="font-semibold text-coral-ink">미달 {below}개</span>. 개인을 알아볼 수 있는 값은
            보여주지 않아요.
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {q.data.metrics.map((m) => (
              <MetricCard key={m.id} m={m} />
            ))}
          </div>
        </section>
      )}
      <SampleForm metrics={q.data.metrics} />
    </div>
  );
}
