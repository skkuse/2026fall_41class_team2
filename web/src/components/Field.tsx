import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

export function Field({
  label,
  htmlFor,
  hint,
  error,
  children,
  className,
}: {
  label: ReactNode;
  htmlFor?: string;
  hint?: ReactNode;
  error?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <label htmlFor={htmlFor} className="text-sub font-semibold text-green-dk">
        {label}
      </label>
      {children}
      {error ? (
        <p role="alert" className="text-cap text-coral-ink">
          {error}
        </p>
      ) : (
        hint && <p className="text-cap text-ink">{hint}</p>
      )}
    </div>
  );
}
