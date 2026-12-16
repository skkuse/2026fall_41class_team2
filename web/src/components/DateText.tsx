import { formatDue, formatRemaining, formatFullDateTime } from '@/lib/time';
import { cn } from '@/lib/cn';

/** KST로 "오늘 23:59", "내일 09:00", "11/14(금) 18:00". */
export function DateText({ value, className }: { value: string; className?: string }) {
  return (
    <time dateTime={value} title={formatFullDateTime(value)} className={cn('tabular', className)}>
      {formatDue(value)}
    </time>
  );
}

/** 남은 시간 "3시간 남음"/"2일 지남". */
export function RemainingText({ value, className }: { value: string; className?: string }) {
  return <span className={cn('tabular text-cap text-ink', className)}>{formatRemaining(value)}</span>;
}
