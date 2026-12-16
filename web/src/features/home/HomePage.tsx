import { useRef, useState } from 'react';
import { useHome } from '@/api/queries';
import { ErrorState } from '@/components/ErrorState';
import { Panel } from '@/components/Panel';
import { Skeleton, SkeletonCards, SkeletonRows } from '@/components/Skeleton';
import { PlanPanel } from '@/features/plan/PlanPanel';
import { RecommendationsPanel } from '@/features/recommendations/RecommendationsPanel';
import { TasksPanel } from '@/features/tasks/TasksPanel';
import { formatHomeDate } from '@/lib/time';
import { Banner } from './Banner';
import { MustKnowPanel } from './MustKnowPanel';

export const POLL_MS = 5000;
export const MAX_POLLS = 24;

function HomeSkeleton() {
  return (
    <div className="flex flex-col gap-4" role="status" aria-label="홈 불러오는 중">
      <Skeleton className="h-12 w-full rounded-panel" />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <Panel title="할 일">
          <SkeletonRows rows={6} />
        </Panel>
        <Panel title="오늘의 플랜">
          <SkeletonRows rows={5} />
        </Panel>
      </div>
      <Panel title="나를 위한 추천">
        <SkeletonCards count={6} className="grid-cols-1 sm:grid-cols-2 xl:grid-cols-3" />
      </Panel>
    </div>
  );
}

/** 홈 `/`: 배너, 할 일, 오늘의 플랜, 꼭 알아야 할 것, 추천 (README 12.4). */
export function HomePage() {
  // 카드가 preparing이면 5초마다 다시 불러온다(최대 24회, README 12.5).
  const pollStart = useRef<number | null>(null);
  const [pollExhausted, setPollExhausted] = useState(false);
  const home = useHome({
    refetchInterval: (query) => {
      if (query.state.data?.cards.status !== 'preparing') {
        pollStart.current = null;
        queueMicrotask(() => setPollExhausted(false));
        return false;
      }
      if (pollStart.current === null) pollStart.current = query.state.dataUpdateCount;
      if (query.state.dataUpdateCount - pollStart.current < MAX_POLLS) return POLL_MS;
      queueMicrotask(() => setPollExhausted(true));
      return false;
    },
  });
  const retry = () => void home.refetch();

  return (
    <div>
      <div className="home-grid border-b border-line">
        <div className="mx-auto max-w-[var(--workspace-max)] px-6 pt-8 pb-6">
          <p className="text-hero font-semibold text-green-dk">{formatHomeDate()}</p>
        </div>
      </div>
      <div className="mx-auto flex max-w-[var(--workspace-max)] flex-col gap-4 px-6 py-6">
        {home.isPending ? (
          <HomeSkeleton />
        ) : home.isError ? (
          <ErrorState message={home.error.message} onRetry={retry} />
        ) : (
          <>
            <Banner banner={home.data.banner} onRetry={retry} />
            <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
              <TasksPanel section={home.data.tasks} candidates={home.data.candidates} onRetry={retry} />
              <PlanPanel plan={home.data.plan} tasks={home.data.tasks.items ?? []} onRetry={retry} />
            </div>
            <MustKnowPanel section={home.data.must_know} onRetry={retry} />
            <RecommendationsPanel cards={home.data.cards} onRetry={retry} pollExhausted={pollExhausted} />
          </>
        )}
      </div>
    </div>
  );
}
