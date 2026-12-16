import { RotateCw } from 'lucide-react';
import { cn } from '@/lib/cn';
import { Button } from './Button';

/** coral-50 상자, "불러오지 못했어요" + '다시 시도'. 다른 칸에 영향 없음. */
export function ErrorState({
  onRetry,
  message,
  className,
}: {
  onRetry?: () => void;
  message?: string;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        'flex flex-wrap items-center justify-between gap-3 rounded-card bg-coral-50 px-4 py-3 text-coral-ink',
        className,
      )}
    >
      <div>
        <p className="text-body font-semibold">불러오지 못했어요</p>
        {message && <p className="text-sub">{message}</p>}
      </div>
      {onRetry && (
        <Button size="sm" variant="danger" onClick={onRetry} icon={<RotateCw className="size-3.5" />}>
          다시 시도
        </Button>
      )}
    </div>
  );
}
