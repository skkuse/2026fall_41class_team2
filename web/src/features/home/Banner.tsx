import type { HomeResponse } from '@/api/types';
import { ErrorState } from '@/components/ErrorState';

function Progress({ value, label }: { value: number; label: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(value)}
      className="h-2 w-28 overflow-hidden rounded-badge bg-green-50"
    >
      <div className="h-full rounded-badge bg-amber transition-[width]" style={{ width: `${value}%` }} />
    </div>
  );
}

/** 경고 배너: 임박·지연, 이번 주 완료율, 놓친 마감 (README 3.2). */
export function Banner({ banner, onRetry }: { banner: HomeResponse['banner']; onRetry: () => void }) {
  if (banner.status === 'error') return <ErrorState onRetry={onRetry} />;
  const imminent = banner.imminent ?? 0;
  const overdue = banner.overdue ?? 0;
  const total = banner.week_total ?? 0;
  const done = banner.week_done_on_time ?? 0;
  const missed = banner.missed ?? 0;
  const rate = total ? (done / total) * 100 : 0;
  const calm = imminent === 0 && overdue === 0;

  const week =
    total > 0 ? (
      <span className="flex items-center gap-2">
        <span className="tabular">
          이번 주 {total}개 중 {done}개 완료
        </span>
        <Progress value={rate} label="이번 주 완료율" />
      </span>
    ) : (
      <span>이번 주 마감인 할 일이 없어요</span>
    );

  return (
    <section
      aria-label="경고 배너"
      className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-panel border border-line bg-paper px-5 py-3 text-body shadow-panel"
    >
      {calm ? (
        <>
          <span className="font-semibold text-green-dk">이번 주 할 일을 잘 챙기고 있어요</span>
          {week}
        </>
      ) : (
        <>
          <span className="flex items-center gap-2 font-semibold">
            <span aria-hidden className="size-2.5 rounded-full bg-amber" />
            <span className="rounded-badge bg-amber-50 px-2 text-amber-ink">임박 {imminent}</span>
          </span>
          <span className="flex items-center gap-2 font-semibold">
            <span aria-hidden className="size-2.5 rounded-full bg-coral" />
            <span className="rounded-badge bg-coral-50 px-2 text-coral-ink">지연 {overdue}</span>
          </span>
          {week}
          {missed > 0 && <span className="tabular text-coral-ink">놓친 마감 {missed}</span>}
        </>
      )}
    </section>
  );
}
