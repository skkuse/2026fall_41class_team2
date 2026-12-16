import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { Spinner } from './Spinner';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'md' | 'sm';

const VARIANT: Record<Variant, string> = {
  primary: 'bg-green text-on-green hover:bg-green-dk active:bg-green-dk disabled:bg-green/50',
  secondary:
    'border border-line bg-paper text-green-dk hover:bg-green-50 active:bg-green-50 disabled:text-ink/60',
  ghost: 'text-green hover:bg-green-50 active:bg-green-50 disabled:text-ink/50',
  danger: 'text-coral-ink hover:bg-coral-50 active:bg-coral-50 border border-coral/40 disabled:opacity-50',
};

const SIZE: Record<Size, string> = {
  md: 'h-9 px-4 text-body gap-1.5',
  sm: 'h-7 px-2.5 text-sub gap-1',
};

export function buttonClass(variant: Variant = 'secondary', size: Size = 'md', className?: string) {
  return cn(
    'inline-flex shrink-0 items-center justify-center rounded-control font-semibold whitespace-nowrap transition-colors disabled:cursor-not-allowed',
    VARIANT[variant],
    SIZE[size],
    className,
  );
}

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
};

/** 높이 36px, 로딩 중 스피너와 비활성 (README 12.3). */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = 'secondary',
    size = 'md',
    loading,
    icon,
    className,
    children,
    disabled,
    type = 'button',
    ...rest
  },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={buttonClass(variant, size, className)}
      {...rest}
    >
      {loading ? <Spinner className="size-3.5" /> : icon}
      {children}
    </button>
  );
});

export function IconButton({
  label,
  className,
  children,
  type = 'button',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={cn(
        'inline-flex size-8 shrink-0 items-center justify-center rounded-control text-ink transition-colors hover:bg-green-50 hover:text-green-dk disabled:opacity-40',
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}
