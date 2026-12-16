import { ExternalLink as ExternalIcon } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { useAdminReports, useResolveReport } from '@/api/queries';
import type { AdminReport, Resolution } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { Tabs } from '@/components/Tabs';
import { cn } from '@/lib/cn';
import { REPORT_KIND_LABEL, RESOLUTION_LABEL } from '@/lib/labels';
import { formatFullDateTime } from '@/lib/time';

const REGRESSION_CHECKLIST = [
  '졸업 규칙 YAML을 고쳐 배포했어요',
  'evaluation/grad_cases에 회귀 사례로 추가했어요',
  '회귀 시험(M-07~M-11)이 통과하는지 확인했어요',
];

function Detail({ r }: { r: AdminReport }) {
  const resolve = useResolveReport();
  const [resolution, setResolution] = useState<Resolution | ''>(r.resolution ?? '');
  const [note, setNote] = useState(r.admin_note ?? '');
  const [checks, setChecks] = useState<boolean[]>(REGRESSION_CHECKLIST.map(() => false));
  const done = r.status === 'resolved';

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">{REPORT_KIND_LABEL[r.kind]}</Badge>
        {done ? <Badge tone="done">처리됨</Badge> : <Badge tone="amber">열림</Badge>}
        <span className="tabular ml-auto text-cap text-ink">{formatFullDateTime(r.created_at)}</span>
      </div>
      <section className="flex flex-col gap-1">
        <h3 className="text-sub font-semibold">신고 내용</h3>
        <p className="rounded-card bg-cream/60 px-3 py-2 whitespace-pre-wrap">{r.content}</p>
      </section>
      {(r.question || r.answer) && (
        <section className="flex flex-col gap-2">
          <h3 className="text-sub font-semibold">학생의 질문과 답</h3>
          {r.question && <p className="self-end rounded-card bg-green-50 px-3 py-2 text-sub">{r.question}</p>}
          {r.answer && (
            <p className="rounded-card border border-line px-3 py-2 text-sub whitespace-pre-wrap">
              {r.answer}
            </p>
          )}
          {r.answer_payload && (
            <details className="text-cap">
              <summary className="cursor-pointer text-ink">답의 코드 결과(payload) 보기</summary>
              <pre className="mt-1 max-h-64 overflow-auto rounded-md bg-cream p-2 text-[11px]">
                {JSON.stringify(r.answer_payload, null, 2)}
              </pre>
            </details>
          )}
        </section>
      )}
      {r.ref_url && (
        <ExternalLink
          href={r.ref_url}
          className="flex items-center gap-1 text-sub text-green hover:underline"
        >
          관련 조항·원문 <ExternalIcon className="size-3.5" aria-hidden />
        </ExternalLink>
      )}
      <fieldset className="flex flex-col gap-2" disabled={resolve.isPending}>
        <legend className="mb-1 text-sub font-semibold">원인</legend>
        <div className="grid grid-cols-2 gap-1.5">
          {(Object.keys(RESOLUTION_LABEL) as Resolution[]).map((k) => (
            <label
              key={k}
              className={cn(
                'flex cursor-pointer items-center gap-2 rounded-control border px-3 py-2 text-sub',
                resolution === k ? 'border-green bg-green-50' : 'border-line',
              )}
            >
              <input
                type="radio"
                name={`res-${r.report_id}`}
                checked={resolution === k}
                onChange={() => setResolution(k)}
              />
              {RESOLUTION_LABEL[k]}
            </label>
          ))}
        </div>
        {resolution === 'rule_data_error' && (
          <div className="rounded-card bg-amber-50 p-3 text-sub text-amber-ink">
            <p className="mb-1 font-semibold">회귀 사례로 추가</p>
            {REGRESSION_CHECKLIST.map((c, i) => (
              <label key={c} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={checks[i]}
                  onChange={(e) => setChecks((cs) => cs.map((v, j) => (j === i ? e.target.checked : v)))}
                />
                {c}
              </label>
            ))}
            <p className="mt-1 text-cap">규칙 데이터는 화면에서 고치지 않고 YAML을 고쳐 배포해요.</p>
          </div>
        )}
        <label htmlFor={`note-${r.report_id}`} className="text-sub font-semibold">
          처리 메모
        </label>
        <textarea
          id={`note-${r.report_id}`}
          rows={3}
          maxLength={1000}
          className="field"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        <Button
          variant="primary"
          className="self-end"
          disabled={!resolution}
          loading={resolve.isPending}
          onClick={() =>
            resolution &&
            resolve.mutate(
              { id: r.report_id, resolution, note },
              {
                onSuccess: () => toast.success('처리했어요'),
                onError: (e) => toast.error(errorMessage(e)),
              },
            )
          }
        >
          {done ? '처리 내용 고치기' : '처리 완료'}
        </Button>
      </fieldset>
    </div>
  );
}

/** 오류 신고·확인 작업 탭 (README 3.11-1). */
export default function ReportsTab() {
  const [status, setStatus] = useState<'open' | 'resolved' | 'all'>('open');
  const [kind, setKind] = useState<'all' | 'student' | 'auto' | 'task'>('all');
  const [selected, setSelected] = useState<number | null>(null);
  const q = useAdminReports(status, kind);
  const items = q.data?.items ?? [];
  const current = items.find((r) => r.report_id === selected) ?? items[0];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-4">
        <Tabs
          label="상태"
          value={status}
          onChange={setStatus}
          items={[
            { id: 'open', label: '열림' },
            { id: 'resolved', label: '처리됨' },
            { id: 'all', label: '전체' },
          ]}
        />
        <Tabs
          label="종류"
          value={kind}
          onChange={setKind}
          items={[
            { id: 'all', label: '모든 종류' },
            { id: 'student', label: '학생 신고' },
            { id: 'auto', label: '자동 신고' },
            { id: 'task', label: '확인 작업' },
          ]}
        />
      </div>
      {q.isPending ? (
        <Panel>
          <SkeletonRows rows={5} />
        </Panel>
      ) : q.isError ? (
        <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />
      ) : items.length === 0 ? (
        <Panel>
          <EmptyState title="처리할 신고가 없어요" />
        </Panel>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <Panel title={`목록 ${items.length}건`} bodyClassName="px-2 pb-2">
            <ul aria-label="신고 목록">
              {items.map((r) => (
                <li key={r.report_id}>
                  <button
                    type="button"
                    aria-current={current?.report_id === r.report_id}
                    onClick={() => setSelected(r.report_id)}
                    className={cn(
                      'flex w-full flex-col gap-1 rounded-control px-3 py-2 text-left',
                      current?.report_id === r.report_id ? 'bg-green-50' : 'hover:bg-green-50/50',
                    )}
                  >
                    <span className="flex items-center gap-1.5">
                      <Badge tone="neutral">{REPORT_KIND_LABEL[r.kind]}</Badge>
                      {r.status === 'resolved' && <Badge tone="done">처리됨</Badge>}
                      <span className="tabular ml-auto text-cap text-ink">
                        {formatFullDateTime(r.created_at)}
                      </span>
                    </span>
                    <span className="line-clamp-2 text-sub">{r.content}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title="상세">{current && <Detail key={current.report_id} r={current} />}</Panel>
        </div>
      )}
    </div>
  );
}
