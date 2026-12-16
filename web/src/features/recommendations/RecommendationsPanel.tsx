import type { HomeResponse } from '@/api/types';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { Panel } from '@/components/Panel';
import { SkeletonCards } from '@/components/Skeleton';
import { formatGenerated } from '@/lib/time';
import { RecCard } from './RecCard';

export const PREPARING_TEXT = '추천을 준비하고 있어요';
export const EMPTY_TEXT = '이번 주에는 맞는 행사가 없습니다';

/** 나를 위한 추천: 3열 × 2행, preparing이면 스켈레톤 6개 (README 3.5, 12.4). */
export function RecommendationsPanel({
  cards,
  onRetry,
  pollExhausted,
}: {
  cards: HomeResponse['cards'];
  onRetry: () => void;
  pollExhausted?: boolean;
}) {
  const items = (cards.items ?? []).filter((c) => c.reaction !== 'not_interested').slice(0, 6);
  return (
    <Panel
      id="recommendations"
      title="나를 위한 추천"
      actions={
        cards.status === 'ok' && cards.generated_at ? (
          <span className="tabular text-cap text-ink">{formatGenerated(cards.generated_at)}</span>
        ) : null
      }
    >
      {cards.status === 'error' ? (
        <ErrorState onRetry={onRetry} />
      ) : cards.status === 'preparing' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sub text-ink" role="status">
            {pollExhausted ? '추천 준비가 늦어지고 있어요. 잠시 후 다시 열어 주세요.' : PREPARING_TEXT}
          </p>
          <SkeletonCards count={6} className="grid-cols-1 sm:grid-cols-2 xl:grid-cols-3" />
        </div>
      ) : cards.status === 'empty' || items.length === 0 ? (
        <EmptyState title={EMPTY_TEXT} description="관심 분야를 바꾸거나 설정에 바라는 점을 적어 보세요." />
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {items.map((c) => (
            <RecCard key={c.rec_id} card={c} />
          ))}
        </div>
      )}
    </Panel>
  );
}
