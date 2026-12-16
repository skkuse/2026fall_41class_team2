import { ExternalLink as ExternalIcon, ListPlus } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { usePostings, usePostingToTasks } from '@/api/queries';
import type { Posting, PostingCategory } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button, buttonClass } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { SkeletonCards } from '@/components/Skeleton';
import { Tabs } from '@/components/Tabs';
import { Workspace } from '@/layout/AppLayout';
import { POSTING_CATEGORIES, POSTING_CATEGORY_LABEL } from '@/lib/labels';
import { formatDday, formatShortDate, kstDayDiff } from '@/lib/time';

function sortPostings(items: Posting[]): Posting[] {
  return [...items].sort((a, b) => {
    if (a.deadline && b.deadline) return a.deadline.localeCompare(b.deadline);
    if (a.deadline) return -1;
    if (b.deadline) return 1;
    return b.fetched_at.localeCompare(a.fetched_at);
  });
}

function PostingCard({ p }: { p: Posting }) {
  const toTasks = usePostingToTasks();
  const [expanded, setExpanded] = useState(false);
  const diff = p.deadline ? kstDayDiff(p.deadline) : null;
  return (
    <article
      aria-label={p.title}
      className="flex flex-col gap-3 rounded-card border border-line bg-paper p-5 shadow-panel"
    >
      <div className="flex items-center gap-2">
        <Badge tone="green">{POSTING_CATEGORY_LABEL[p.category]}</Badge>
        {p.deadline ? (
          <Badge tone={diff !== null && diff <= 3 ? 'imminent' : 'neutral'} className="tabular ml-auto">
            {formatDday(p.deadline)} · {formatShortDate(p.deadline)} 마감
          </Badge>
        ) : (
          <Badge tone="neutral" className="ml-auto">
            마감일 없음
          </Badge>
        )}
      </div>
      <h3 className="text-title font-semibold text-green-dk">{p.title}</h3>
      <dl className="grid grid-cols-[72px_1fr] gap-x-3 gap-y-1 text-sub">
        <dt className="text-ink">연구 분야</dt>
        <dd>{p.field ?? '—'}</dd>
        <dt className="text-ink">인원</dt>
        <dd>{p.headcount ?? '—'}</dd>
        <dt className="text-ink">지원 방법</dt>
        <dd>
          {p.apply_method ? (
            <>
              <span className={expanded ? '' : 'clamp-2'}>{p.apply_method}</span>
              {p.apply_method.length > 60 && (
                <button
                  type="button"
                  onClick={() => setExpanded((v) => !v)}
                  className="mt-0.5 text-cap font-semibold text-green hover:underline"
                >
                  {expanded ? '접기' : '펼치기'}
                </button>
              )}
            </>
          ) : (
            '—'
          )}
        </dd>
      </dl>
      <div className="mt-auto flex items-center gap-2 pt-1">
        <ExternalLink href={p.source_url} className={buttonClass('secondary', 'sm')}>
          원문 보기 <ExternalIcon className="size-3.5" aria-hidden />
        </ExternalLink>
        <Button
          size="sm"
          variant="primary"
          icon={<ListPlus className="size-3.5" />}
          disabled={!p.deadline}
          title={p.deadline ? undefined : '마감일이 있는 공고만 넣을 수 있어요'}
          loading={toTasks.isPending}
          onClick={() =>
            toTasks.mutate(p.posting_id, {
              onSuccess: (r) =>
                r.already ? toast('이미 할 일에 있어요') : toast.success('할 일에 추가되었습니다'),
              onError: (e) => toast.error(errorMessage(e)),
            })
          }
        >
          할 일에 넣기
        </Button>
      </div>
    </article>
  );
}

/** 인턴십·연구실 `/postings` (README 3.8, 12.4). */
export function PostingsPage() {
  const [category, setCategory] = useState<PostingCategory | 'all'>('all');
  const q = usePostings(category);
  return (
    <Workspace>
      <div className="flex flex-col gap-4">
        <p className="rounded-card bg-amber-50 px-4 py-2.5 text-sub text-amber-ink">
          지원은 공고에 적힌 방법으로 직접 해 주세요. SKKEY는 지원서를 받지 않아요.
        </p>
        <Tabs
          label="공고 분류"
          value={category}
          onChange={setCategory}
          items={[
            { id: 'all' as const, label: '전체' },
            ...POSTING_CATEGORIES.map((c) => ({ id: c.id, label: c.label })),
          ]}
        />
        {q.isPending ? (
          <SkeletonCards count={4} className="grid-cols-1 md:grid-cols-2" />
        ) : q.isError ? (
          <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />
        ) : q.data.items.length === 0 ? (
          <EmptyState
            title="지금 모집 중인 공고가 없어요"
            description="학교·학과 홈페이지의 새 모집 글은 6시간 안에 보여요."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {sortPostings(q.data.items).map((p) => (
              <PostingCard key={p.posting_id} p={p} />
            ))}
          </div>
        )}
      </div>
    </Workspace>
  );
}
