import { Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { useNotices } from '@/api/queries';
import type { NoticeCategory } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Skeleton } from '@/components/Skeleton';
import { Workspace } from '@/layout/AppLayout';
import { NOTICE_CATEGORY_LABEL } from '@/lib/labels';
import { formatDate, formatShortDate, kstDayDiff } from '@/lib/time';

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}

function NewsList({ category }: { category: NoticeCategory }) {
  const [input, setInput] = useState('');
  const q = useDebounced(input.trim(), 300);
  const notices = useNotices(category, q);
  const items = notices.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="relative max-w-md">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink"
          aria-hidden
        />
        <input
          type="search"
          aria-label="소식 검색"
          placeholder="제목·요약으로 검색"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          className="field pl-9"
        />
      </div>
      <section className="rounded-panel border border-line bg-paper shadow-panel" aria-label="소식 목록">
        {notices.isPending ? (
          <div role="status" aria-label="불러오는 중" className="flex flex-col">
            {Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="flex flex-col gap-2 border-b border-line px-5 py-4 last:border-b-0">
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-3 w-5/6" />
                <Skeleton className="h-3 w-24" />
              </div>
            ))}
          </div>
        ) : notices.isError ? (
          <div className="p-5">
            <ErrorState message={notices.error.message} onRetry={() => void notices.refetch()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            title={q ? `‘${q}’에 맞는 소식이 없어요` : '아직 올라온 소식이 없어요'}
            description={q ? '다른 낱말로 찾아보세요.' : '새 글은 홈페이지에 올라온 뒤 6시간 안에 보여요.'}
          />
        ) : (
          <ul>
            {items.map((n) => {
              const d = n.deadline ? kstDayDiff(n.deadline) : null;
              return (
                <li key={n.notice_id} className="border-b border-line last:border-b-0">
                  <ExternalLink
                    href={n.url}
                    className="flex flex-col gap-1 px-5 py-4 transition-colors hover:bg-green-50/60"
                  >
                    <span className="flex items-start gap-2">
                      <span className="flex-1 font-semibold text-green-dk">{n.title}</span>
                      {n.deadline && (
                        <Badge
                          tone={d !== null && d < 0 ? 'neutral' : d !== null && d <= 3 ? 'imminent' : 'green'}
                        >
                          {formatShortDate(n.deadline)}까지
                        </Badge>
                      )}
                    </span>
                    <span className="text-sub text-ink">{n.summary}</span>
                    <span className="tabular text-cap text-ink">게시 {formatDate(n.posted_at)}</span>
                  </ExternalLink>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {notices.hasNextPage && (
        <Button
          variant="secondary"
          className="self-center"
          loading={notices.isFetchingNextPage}
          onClick={() => void notices.fetchNextPage()}
        >
          더 보기
        </Button>
      )}
    </div>
  );
}

/** 학교 소식 `/news/:category`: 최신순 20개씩(더 보기), 행 전체가 원문 링크 (README 3.4, 12.4). */
export function NewsPage() {
  const { category = '' } = useParams();
  const valid = category in NOTICE_CATEGORY_LABEL;
  return (
    <Workspace>
      {valid ? (
        <NewsList key={category} category={category as NoticeCategory} />
      ) : (
        <EmptyState title="없는 소식 분류예요" />
      )}
    </Workspace>
  );
}
