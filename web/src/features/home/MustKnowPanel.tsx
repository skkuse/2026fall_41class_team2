import { ExternalLink as ExternalIcon } from 'lucide-react';
import type { HomeResponse } from '@/api/types';
import { Badge } from '@/components/Badge';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Panel } from '@/components/Panel';
import { formatShortDate, kstDayDiff } from '@/lib/time';

/** 꼭 알아야 할 것: 행마다 왼쪽 호박색 띠. 없으면 칸을 숨긴다 (README 12.4). */
export function MustKnowPanel({
  section,
  onRetry,
}: {
  section: HomeResponse['must_know'];
  onRetry: () => void;
}) {
  if (section.status === 'error')
    return (
      <Panel title="꼭 알아야 할 것">
        <ErrorState onRetry={onRetry} />
      </Panel>
    );
  const items = section.items ?? [];
  if (items.length === 0) return null;
  return (
    <Panel title="꼭 알아야 할 것" id="must-know">
      <ul className="flex flex-col gap-2">
        {items.map((it) => {
          const d = it.deadline ? kstDayDiff(it.deadline) : null;
          return (
            <li key={it.notice_id} className="flex items-start gap-3 rounded-card bg-cream/60 py-2 pr-3 pl-0">
              <span aria-hidden className="w-1 self-stretch rounded-full bg-amber" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-green-dk">{it.title}</p>
                <p className="text-sub text-ink">{it.summary}</p>
              </div>
              {it.deadline && (
                <Badge tone={d !== null && d <= 3 ? 'imminent' : 'neutral'}>
                  {formatShortDate(it.deadline)}까지
                </Badge>
              )}
              <ExternalLink
                href={it.url}
                aria-label={`${it.title} 원문`}
                className="mt-0.5 text-green hover:text-green-dk"
              >
                <ExternalIcon className="size-4" />
              </ExternalLink>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
