import { AlertCircle } from 'lucide-react';
import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

export type BadgeTone =
  'imminent' | 'overdue' | 'done' | 'check' | 'neutral' | 'green' | 'amber' | 'coral' | 'solid';

const TONE: Record<BadgeTone, string> = {
  imminent: 'bg-amber-50 text-amber-ink',
  overdue: 'bg-coral-50 text-coral-ink',
  done: 'bg-green-50 text-green',
  check: 'bg-amber-50 text-amber-ink',
  neutral: 'bg-cream text-ink border border-line',
  green: 'bg-green-50 text-green-dk',
  amber: 'bg-amber-50 text-amber-ink',
  coral: 'bg-coral-50 text-coral-ink',
  solid: 'bg-green text-on-green',
};

/** 색만으로 상태를 전하지 않도록 항상 글자를 함께 쓴다 (README 12.1). */
export function Badge({
  tone = 'neutral',
  children,
  className,
}: {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        'inline-flex h-5 shrink-0 items-center gap-0.5 rounded-badge px-2 text-cap font-semibold whitespace-nowrap',
        TONE[tone],
        className,
      )}
    >
      {tone === 'check' && <AlertCircle aria-hidden className="size-3" />}
      {children}
    </span>
  );
}

export function StateBadge({ state }: { state: 'imminent' | 'overdue' | 'todo' | 'done' }) {
  if (state === 'imminent') return <Badge tone="imminent">임박</Badge>;
  if (state === 'overdue') return <Badge tone="overdue">지연</Badge>;
  if (state === 'done') return <Badge tone="done">완료</Badge>;
  return null;
}

export function CheckBadge({ children = '확인 필요' }: { children?: ReactNode }) {
  return <Badge tone="check">{children}</Badge>;
}
