import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { KeyMark } from './Logo';

/** 작은 열쇠 그림 + 한 줄 설명 + (있으면) 행동 버튼. */
export function EmptyState({
  title,
  description,
  action,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('flex flex-col items-center gap-2 px-4 py-8 text-center', className)}>
      <KeyMark className="h-6 opacity-70" />
      <p className="text-body font-semibold text-green-dk">{title}</p>
      {description && <p className="text-sub text-ink">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
