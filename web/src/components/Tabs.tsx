import { cn } from '@/lib/cn';

export function Tabs<T extends string>({
  items,
  value,
  onChange,
  label,
  className,
}: {
  items: { id: T; label: string; count?: number; disabled?: boolean }[];
  value: T;
  onChange: (v: T) => void;
  label: string;
  className?: string;
}) {
  return (
    <div role="tablist" aria-label={label} className={cn('flex flex-wrap gap-1', className)}>
      {items.map((it) => {
        const selected = it.id === value;
        return (
          <button
            key={it.id}
            type="button"
            role="tab"
            aria-selected={selected}
            disabled={it.disabled}
            onClick={() => onChange(it.id)}
            className={cn(
              'h-8 rounded-control px-3 text-sub font-semibold transition-colors disabled:opacity-40',
              selected ? 'bg-green-50 text-green-dk' : 'text-ink hover:bg-green-50/60',
            )}
          >
            {it.label}
            {it.count !== undefined && <span className="tabular ml-1 text-cap text-ink">{it.count}</span>}
          </button>
        );
      })}
    </div>
  );
}
