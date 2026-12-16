import { cn } from '@/lib/cn';

/** 표지의 열쇠: 호박색 고리 + 산호색 중심 점 + 오른쪽 막대, 막대 아래 이빨 세 개가 막대그래프처럼 높아짐 (README 12.1). */
export function KeyMark({ className, title }: { className?: string; title?: string }) {
  return (
    <svg
      viewBox="0 0 62 32"
      className={cn('h-6 w-auto', className)}
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      <circle cx="16" cy="16" r="9.5" fill="none" stroke="var(--color-amber)" strokeWidth="5" />
      <circle cx="16" cy="16" r="3.4" fill="var(--color-coral)" />
      <rect x="24" y="13.5" width="36" height="5" rx="2.5" fill="var(--color-amber)" />
      <rect x="38" y="17" width="5" height="5" rx="1.2" fill="var(--color-amber)" />
      <rect x="45.5" y="17" width="5" height="8" rx="1.2" fill="var(--color-amber)" />
      <rect x="53" y="17" width="5" height="11" rx="1.2" fill="var(--color-amber)" />
    </svg>
  );
}

export function Logo({ className, size = 'md' }: { className?: string; size?: 'md' | 'lg' }) {
  return (
    <span className={cn('inline-flex items-center gap-2', className)}>
      <KeyMark className={size === 'lg' ? 'h-12' : 'h-6'} />
      <span
        className={cn(
          'font-extrabold tracking-tight',
          size === 'lg' ? 'text-[56px] leading-none' : 'text-[20px]',
        )}
      >
        SKKEY
      </span>
    </span>
  );
}
