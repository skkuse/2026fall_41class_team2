import { ArrowUpRight } from 'lucide-react';
import { useLinks } from '@/api/queries';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Skeleton } from '@/components/Skeleton';
import { Workspace } from '@/layout/AppLayout';

export function domainOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

/** 바로가기 `/links`: 링크 타일 격자, 끊긴 링크는 학생 화면에서 숨긴다 (README 3.9, 12.4). */
export function LinksPage() {
  const q = useLinks();
  const items = (q.data?.items ?? [])
    .filter((l) => l.is_alive !== false)
    .sort((a, b) => a.sort_order - b.sort_order);
  return (
    <Workspace>
      {q.isPending ? (
        <div
          role="status"
          aria-label="불러오는 중"
          className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4"
        >
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-20 rounded-card" />
          ))}
        </div>
      ) : q.isError ? (
        <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState title="등록된 바로가기가 없어요" />
      ) : (
        <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
          {items.map((l) => (
            <li key={l.link_id}>
              <ExternalLink
                href={l.url}
                className="group flex h-full flex-col gap-1 rounded-card border border-line bg-paper p-4 shadow-panel transition-colors hover:border-green/40 hover:bg-green-50/50"
              >
                <span className="flex items-center gap-1 font-semibold text-green-dk">
                  {l.name}
                  <ArrowUpRight className="ml-auto size-4 text-ink group-hover:text-green" aria-hidden />
                </span>
                <span className="truncate text-cap text-ink">{domainOf(l.url)}</span>
              </ExternalLink>
            </li>
          ))}
        </ul>
      )}
    </Workspace>
  );
}
