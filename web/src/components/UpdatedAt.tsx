import { formatRelative } from '@/lib/time';

export function UpdatedAt({
  at,
  suffix = '갱신',
}: {
  at: string | Date | null | undefined;
  suffix?: string;
}) {
  if (!at) return null;
  return (
    <span className="tabular text-cap text-ink">
      {formatRelative(at)} {suffix}
    </span>
  );
}
