import { useId, type ReactNode } from 'react';
import { cn } from '@/lib/cn';

/** paper 면, 14px 모서리, 머리: 제목(16px SemiBold) + UpdatedAt + 동작 버튼. */
export function Panel({
  title,
  meta,
  actions,
  children,
  className,
  bodyClassName,
  as: Tag = 'section',
  id,
}: {
  title?: ReactNode;
  meta?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  as?: 'section' | 'div';
  id?: string;
}) {
  const autoId = useId();
  const headingId = title ? (id ? `${id}-title` : autoId) : undefined;
  return (
    <Tag
      id={id}
      aria-labelledby={headingId}
      className={cn('rounded-panel border border-line bg-paper shadow-panel', className)}
    >
      {(title || actions || meta) && (
        <header className="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 pt-4 pb-3">
          {title && (
            <h2 id={headingId} className="text-title font-semibold text-green-dk">
              {title}
            </h2>
          )}
          {meta && <div className="text-cap text-ink">{meta}</div>}
          {actions && <div className="ml-auto flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn('px-5 pb-5', !(title || actions || meta) && 'pt-5', bodyClassName)}>{children}</div>
    </Tag>
  );
}
