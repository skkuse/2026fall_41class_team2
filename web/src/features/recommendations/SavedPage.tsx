import { Link } from 'react-router';
import { useRecommendations } from '@/api/queries';
import { buttonClass } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { SkeletonCards } from '@/components/Skeleton';
import { Workspace } from '@/layout/AppLayout';
import { RecCard } from './RecCard';

/** 저장한 카드 `/saved`: 끝난 행사는 흐리게 + '종료' 배지, 저장 취소 (README 12.4). */
export function SavedPage() {
  const q = useRecommendations(true);
  return (
    <Workspace>
      <p className="mb-4 text-sub text-ink">추천 카드에서 저장한 행사예요. 끝난 행사는 ‘종료’로 표시해요.</p>
      {q.isPending ? (
        <SkeletonCards count={6} className="grid-cols-1 sm:grid-cols-2 xl:grid-cols-3" />
      ) : q.isError ? (
        <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />
      ) : q.data.items.filter((c) => c.reaction === 'saved').length === 0 ? (
        <EmptyState
          title="저장한 카드가 없어요"
          description="홈의 추천 카드에서 ‘저장’을 누르면 여기에 모여요."
          action={
            <Link to="/" className={buttonClass('primary')}>
              추천 보러 가기
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {q.data.items
            .filter((c) => c.reaction === 'saved')
            .map((c) => (
              <RecCard key={c.rec_id} card={c} mode="saved" />
            ))}
        </div>
      )}
    </Workspace>
  );
}
