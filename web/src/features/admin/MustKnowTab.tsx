import { ExternalLink as ExternalIcon, Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { useAdminNotices, useDeleteMustKnow, usePutMustKnow } from '@/api/queries';
import type { AdminNotice } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { NOTICE_CATEGORY_LABEL } from '@/lib/labels';
import { formatDate, formatDateTime, isoToKstInput, kstLocalToIso } from '@/lib/time';

function NoticeTitle({ n }: { n: AdminNotice }) {
  return (
    <div className="min-w-0 flex-1">
      <p className="flex flex-wrap items-center gap-1.5">
        {n.is_academic && <Badge tone="amber">학사일정</Badge>}
        <Badge tone="neutral">{NOTICE_CATEGORY_LABEL[n.category]}</Badge>
        <span className="font-semibold">{n.title}</span>
        <ExternalLink href={n.url} aria-label={`${n.title} 원문`} className="text-ink hover:text-green">
          <ExternalIcon className="size-3.5" />
        </ExternalLink>
      </p>
      <p className="truncate text-cap text-ink">
        게시 {formatDate(n.posted_at)}
        {n.deadline && ` · 기한 ${formatDateTime(n.deadline)}`}
      </p>
    </div>
  );
}

function PublishRow({ n }: { n: AdminNotice }) {
  const put = usePutMustKnow();
  const now = new Date();
  const [from, setFrom] = useState(isoToKstInput(n.must_from ?? now));
  const [to, setTo] = useState(isoToKstInput(n.must_to ?? n.deadline ?? new Date(now.getTime() + 7 * 864e5)));
  const invalid = !from || !to || from >= to;
  return (
    <li className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0 lg:flex-row lg:items-center">
      <NoticeTitle n={n} />
      <div className="flex flex-wrap items-center gap-1.5">
        <input
          type="datetime-local"
          aria-label={`${n.title} 노출 시작`}
          className="field h-8 w-48 px-2 text-sub"
          value={from}
          onChange={(e) => setFrom(e.target.value)}
        />
        <span className="text-ink">~</span>
        <input
          type="datetime-local"
          aria-label={`${n.title} 노출 끝`}
          className="field h-8 w-48 px-2 text-sub"
          value={to}
          onChange={(e) => setTo(e.target.value)}
        />
        <Button
          size="sm"
          variant="primary"
          disabled={invalid}
          loading={put.isPending}
          onClick={() =>
            put.mutate(
              { id: n.notice_id, from: kstLocalToIso(from), to: kstLocalToIso(to) },
              {
                onSuccess: () => toast.success('꼭 알아야 할 것에 올렸어요'),
                onError: (e) => toast.error(errorMessage(e)),
              },
            )
          }
        >
          {n.must_from ? '기간 고치기' : '올리기'}
        </Button>
      </div>
    </li>
  );
}

function ListedRow({ n, canRemove }: { n: AdminNotice; canRemove: boolean }) {
  const del = useDeleteMustKnow();
  return (
    <li className="flex items-center gap-3 border-b border-line py-2.5 last:border-b-0">
      <span aria-hidden className="w-1 self-stretch rounded-full bg-amber" />
      <NoticeTitle n={n} />
      <span className="tabular text-cap text-ink">
        {n.must_from && formatDateTime(n.must_from)} ~ {n.must_to && formatDateTime(n.must_to)}
      </span>
      {canRemove && (
        <Button size="sm" variant="danger" loading={del.isPending} onClick={() => del.mutate(n.notice_id)}>
          내리기
        </Button>
      )}
    </li>
  );
}

/** 꼭 알아야 할 것 탭 (README 3.11-2). */
export default function MustKnowTab() {
  const [input, setInput] = useState('');
  const [q, setQ] = useState('');
  useEffect(() => {
    const id = window.setTimeout(() => setQ(input.trim()), 300);
    return () => window.clearTimeout(id);
  }, [input]);
  const list = useAdminNotices(q);
  const sorted = [...(list.data?.items ?? [])].sort((a, b) => Number(b.is_academic) - Number(a.is_academic));

  const section = (title: string, items: AdminNotice[] | undefined, canRemove: boolean, empty: string) => (
    <Panel title={`${title} ${items?.length ?? 0}건`}>
      {!items || items.length === 0 ? (
        <p className="py-1 text-sub text-ink">{empty}</p>
      ) : (
        <ul>
          {items.map((n) => (
            <ListedRow key={n.notice_id} n={n} canRemove={canRemove} />
          ))}
        </ul>
      )}
    </Panel>
  );

  if (list.isPending)
    return (
      <Panel>
        <SkeletonRows rows={6} />
      </Panel>
    );
  if (list.isError) return <ErrorState message={list.error.message} onRetry={() => void list.refetch()} />;

  return (
    <div className="flex flex-col gap-4">
      {section('현재 노출 중', list.data.current, true, '지금 노출 중인 공지가 없어요.')}
      {section('예약', list.data.scheduled, true, '예약한 공지가 없어요.')}
      <Panel title="공지 찾아 올리기">
        <div className="relative mb-3 max-w-md">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink"
            aria-hidden
          />
          <input
            type="search"
            aria-label="공지 검색"
            placeholder="공지 제목으로 검색 (학사일정 공지가 위에)"
            className="field pl-9"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
        </div>
        {sorted.length === 0 ? (
          <EmptyState title="맞는 공지가 없어요" />
        ) : (
          <ul>
            {sorted.map((n) => (
              <PublishRow key={n.notice_id} n={n} />
            ))}
          </ul>
        )}
      </Panel>
      {section('지난', list.data.past, false, '지난 공지가 없어요.')}
    </div>
  );
}
