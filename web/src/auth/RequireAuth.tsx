import { useEffect, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Navigate, useLocation } from 'react-router';
import { homeQuery, useMe } from '@/api/queries';
import { isApiError } from '@/api/errors';
import { ErrorState } from '@/components/ErrorState';
import { KeyMark } from '@/components/Logo';
import { Skeleton } from '@/components/Skeleton';
import { useAuth } from './AuthProvider';

export function FullPageLoading() {
  return (
    <div role="status" aria-label="불러오는 중" className="flex h-full items-center justify-center bg-cream">
      <div className="flex flex-col items-center gap-3">
        <KeyMark className="h-8 animate-skeleton" />
        <Skeleton className="h-3 w-24" />
      </div>
    </div>
  );
}

/**
 * 로그인 여부와 가입 여부를 확인한다 (README 12.4).
 * mode="onboarding"이면 가입 전 사용자만 들여보내고, 가입한 사용자는 홈으로 보낸다.
 */
export function RequireAuth({
  children,
  mode = 'app',
}: {
  children: ReactNode;
  mode?: 'app' | 'onboarding';
}) {
  const { status } = useAuth();
  const location = useLocation();
  const me = useMe(status === 'signedIn');
  const qc = useQueryClient();

  // 홈(/)은 /me 확인을 기다리지 않고 /home도 함께 요청한다.
  // 차례로 부르면 /me 응답 시간만큼 홈이 늦게 뜬다 (SRS 3.3.2 홈 3초).
  const prefetchHome = mode === 'app' && status === 'signedIn' && location.pathname === '/';
  useEffect(() => {
    if (prefetchHome) void qc.prefetchQuery(homeQuery);
  }, [prefetchHome, qc]);

  if (status === 'loading') return <FullPageLoading />;
  if (status === 'signedOut') return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (me.isPending) return <FullPageLoading />;
  if (me.isError) {
    if (isApiError(me.error) && me.error.status === 401) return <FullPageLoading />;
    return (
      <div className="mx-auto mt-24 max-w-md px-6">
        <ErrorState message={me.error.message} onRetry={() => void me.refetch()} />
      </div>
    );
  }
  if (mode === 'app' && !me.data.onboarded) return <Navigate to="/onboarding" replace />;
  if (mode === 'onboarding' && me.data.onboarded) return <Navigate to="/" replace />;
  return <>{children}</>;
}
