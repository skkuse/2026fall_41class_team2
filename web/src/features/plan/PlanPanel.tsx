import { RotateCcw } from 'lucide-react';
import { usePlanReset, useTodoTasks } from '@/api/queries';
import type { HomeResponse, Task } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button } from '@/components/Button';
import { DateText } from '@/components/DateText';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { KindIcon } from '@/components/KindIcon';
import { Panel } from '@/components/Panel';
import { TaskCheckbox } from '@/features/tasks/TasksPanel';
import { formatMinutes } from '@/lib/time';

const SHOWN = 10;

/** 오늘의 플랜: 코드가 정렬한 앞 10개와 합계 예상 시간 (README 3.3). */
export function PlanPanel({
  plan,
  tasks,
  onRetry,
}: {
  plan: HomeResponse['plan'];
  tasks: Task[];
  onRetry: () => void;
}) {
  const reset = usePlanReset();
  const items = [...(plan.items ?? [])].sort((a, b) => a.order - b.order);
  const byId = new Map(tasks.map((t) => [t.task_id, t]));
  const missing = items.slice(0, SHOWN).some((it) => !byId.has(it.task_id));
  // 14일보다 오래 지연된 할 일은 홈 할 일 목록에 없으므로 따로 불러온다.
  const extra = useTodoTasks(plan.status !== 'error' && missing);
  extra.data?.items.forEach((t) => {
    if (!byId.has(t.task_id)) byId.set(t.task_id, t);
  });
  const shown = items.slice(0, SHOWN).flatMap((it) => {
    const t = byId.get(it.task_id);
    return t ? [{ it, t }] : [];
  });

  return (
    <Panel
      id="plan"
      title={
        <>
          오늘의 플랜{' '}
          {plan.status !== 'error' && (
            <span className="tabular text-sub font-normal text-ink">
              ({Math.min(SHOWN, items.length)}/{items.length})
            </span>
          )}
        </>
      }
      actions={
        plan.status !== 'error' && (
          <Button
            size="sm"
            variant="secondary"
            icon={<RotateCcw className="size-3.5" />}
            loading={reset.isPending}
            onClick={() => reset.mutate()}
          >
            재설정
          </Button>
        )
      }
    >
      {plan.status === 'error' ? (
        <ErrorState onRetry={onRetry} />
      ) : items.length === 0 ? (
        <EmptyState
          title="오늘 처리할 일이 없어요"
          description="7일 안에 마감인 할 일이 생기면 여기에 순서대로 보여요."
        />
      ) : (
        <>
          <p className="mb-2 text-sub text-ink">
            오늘 예상{' '}
            <span className="tabular font-semibold text-green-dk">
              {formatMinutes(plan.total_minutes ?? 0)}
            </span>
          </p>
          <ol aria-label="오늘의 플랜" className="flex flex-col">
            {shown.map(({ it, t }) => (
              <li
                key={it.task_id}
                className="flex items-center gap-2.5 border-b border-line py-2 last:border-b-0"
              >
                <span className="tabular w-5 text-right text-sub font-semibold text-ink">{it.order}</span>
                <KindIcon kind={t.kind} />
                <div className="min-w-0 flex-1">
                  <p className="truncate">
                    <span className="strike-line font-semibold" data-done={t.status === 'done'}>
                      {t.title}
                    </span>
                  </p>
                  <p className="flex items-center gap-1.5 text-cap text-ink">
                    <DateText value={t.due_at} />
                    {it.group === 'imminent' && <Badge tone="imminent">임박</Badge>}
                    {it.group === 'overdue' && <Badge tone="overdue">지연</Badge>}
                  </p>
                </div>
                <span className="tabular text-cap text-ink">{t.estimated_minutes}분</span>
                <TaskCheckbox task={t} />
              </li>
            ))}
          </ol>
        </>
      )}
    </Panel>
  );
}
