import { Bookmark, CalendarDays, ExternalLink as ExternalIcon, MapPin, X } from 'lucide-react';
import { useState } from 'react';
import { useReactCard } from '@/api/queries';
import type { Card } from '@/api/types';
import { Badge } from '@/components/Badge';
import { ExternalLink } from '@/components/ExternalLink';
import { cn } from '@/lib/cn';
import { CARD_KIND_LABEL } from '@/lib/labels';
import { formatDue, formatShortDate, kstDayDiff } from '@/lib/time';

const STRIP: Record<Card['kind'], string> = { event: 'bg-green', lecture: 'bg-amber', club: 'bg-coral' };
const KIND_TONE = { event: 'green', lecture: 'amber', club: 'coral' } as const;

function when(card: Card): string {
  if (card.always_open || (!card.starts_at && !card.ends_at)) return '상시 모집';
  if (card.starts_at && card.ends_at && kstDayDiff(card.ends_at, new Date(card.starts_at)) > 0)
    return `${formatShortDate(card.starts_at)} ~ ${formatShortDate(card.ends_at)}`;
  return formatDue((card.starts_at ?? card.ends_at)!);
}

/** 추천 카드: 위쪽 6px 띠 색으로 종류 구분 + 종류 글자 배지 (README 12.4). */
export function RecCard({ card, mode = 'home' }: { card: Card; mode?: 'home' | 'saved' }) {
  const react = useReactCard();
  const [leaving, setLeaving] = useState(false);
  const saved = card.reaction === 'saved';
  const ended = !!card.ended;
  const deadlineDiff = card.apply_deadline ? kstDayDiff(card.apply_deadline) : null;
  const deadlineSoon = deadlineDiff !== null && deadlineDiff >= 0 && deadlineDiff <= 3;

  const notInterested = () => {
    setLeaving(true);
    // 카드가 접히는 움직임 뒤에 낙관적으로 숨긴다(실패하면 되돌림).
    window.setTimeout(() => react.mutate({ recId: card.rec_id, reaction: 'not_interested' }), 150);
  };

  return (
    <article
      aria-label={card.title}
      className={cn(
        'flex flex-col overflow-hidden rounded-card border border-line bg-paper transition-all duration-150',
        saved && mode === 'home' && 'border-green/40 bg-green-50/50',
        ended && 'opacity-60',
        leaving && 'scale-95 opacity-0',
      )}
    >
      <div aria-hidden className={cn('h-1.5', STRIP[card.kind])} />
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex items-center gap-1.5">
          <Badge tone={KIND_TONE[card.kind]}>{CARD_KIND_LABEL[card.kind]}</Badge>
          {ended && <Badge tone="neutral">종료</Badge>}
        </div>
        <h3 className="clamp-2 min-h-[42px] text-body font-semibold text-green-dk">{card.title}</h3>
        <dl className="flex flex-col gap-1 text-sub text-ink">
          <div className="flex items-center gap-1.5">
            <dt className="sr-only">일시</dt>
            <CalendarDays className="size-3.5 shrink-0" aria-hidden />
            <dd className="tabular truncate">{when(card)}</dd>
          </div>
          {card.apply_deadline && (
            <div className="flex items-center gap-1.5">
              <dt className="shrink-0">신청 마감</dt>
              <dd className="tabular flex items-center gap-1.5">
                {formatShortDate(card.apply_deadline)}
                {deadlineSoon && !ended && <Badge tone="imminent">임박</Badge>}
              </dd>
            </div>
          )}
          {card.place && (
            <div className="flex items-center gap-1.5">
              <dt className="sr-only">장소</dt>
              <MapPin className="size-3.5 shrink-0" aria-hidden />
              <dd className="truncate">{card.place}</dd>
            </div>
          )}
        </dl>
        <div className="mt-auto flex items-center gap-1 pt-2">
          {mode === 'home' ? (
            <>
              <button
                type="button"
                aria-pressed={saved}
                onClick={() => react.mutate({ recId: card.rec_id, reaction: saved ? null : 'saved' })}
                className={cn(
                  'flex h-8 items-center gap-1 rounded-control px-2 text-sub font-semibold transition-colors',
                  saved ? 'bg-green text-on-green' : 'text-green hover:bg-green-50',
                )}
              >
                <Bookmark className={cn('size-4', saved && 'fill-current')} aria-hidden />
                {saved ? '저장됨' : '저장'}
              </button>
              <button
                type="button"
                onClick={notInterested}
                className="flex h-8 items-center gap-1 rounded-control px-2 text-sub text-ink hover:bg-green-50 hover:text-green-dk"
              >
                <X className="size-4" aria-hidden />
                관심 없음
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => react.mutate({ recId: card.rec_id, reaction: null })}
              className="flex h-8 items-center gap-1 rounded-control px-2 text-sub font-semibold text-green hover:bg-green-50"
            >
              <Bookmark className="size-4 fill-current" aria-hidden />
              저장 취소
            </button>
          )}
          <ExternalLink
            href={card.source_url}
            className="ml-auto flex items-center gap-1 text-cap text-ink hover:text-green"
            aria-label={`${card.title} 출처`}
          >
            출처 <ExternalIcon className="size-3.5" aria-hidden />
          </ExternalLink>
        </div>
      </div>
    </article>
  );
}
