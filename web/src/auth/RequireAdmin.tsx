import { ShieldAlert } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { useMe } from '@/api/queries';
import { buttonClass } from '@/components/Button';

/** 운영자만 들어간다. 아니면 403 화면 (README 3.11). */
export function RequireAdmin({ children }: { children: ReactNode }) {
  const { data: me } = useMe();
  if (me?.role !== 'admin') {
    return (
      <div className="mx-auto mt-16 flex max-w-md flex-col items-center gap-3 px-6 text-center" role="alert">
        <ShieldAlert className="size-10 text-coral-ink" aria-hidden />
        <p className="text-cap font-semibold text-coral-ink">403</p>
        <h2 className="text-page font-semibold text-green-dk">운영자만 들어갈 수 있어요</h2>
        <p className="text-sub text-ink">관리자 화면은 운영자 계정에서만 열 수 있습니다.</p>
        <Link to="/" className={buttonClass('primary')}>
          홈으로
        </Link>
      </div>
    );
  }
  return <>{children}</>;
}
