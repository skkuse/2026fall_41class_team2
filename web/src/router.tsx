import { lazy, Suspense, type ReactNode } from 'react';
import { Link, Navigate, Outlet, useRouteError, type RouteObject } from 'react-router';
import { AuthProvider } from '@/auth/AuthProvider';
import type { AuthAdapter } from '@/auth/adapter';
import { RequireAdmin } from '@/auth/RequireAdmin';
import { FullPageLoading, RequireAuth } from '@/auth/RequireAuth';
import { buttonClass } from '@/components/Button';
import { EmptyState } from '@/components/EmptyState';
import { SkeletonRows } from '@/components/Skeleton';
import { AppLayout, Workspace, type RouteHandle } from '@/layout/AppLayout';
import { NOTICE_CATEGORY_LABEL } from '@/lib/labels';
import { LoginPage } from '@/features/login/LoginPage';
import { OnboardingPage } from '@/features/onboarding/OnboardingPage';
import { HomePage } from '@/features/home/HomePage';
import { NewsPage } from '@/features/news/NewsPage';
import { PostingsPage } from '@/features/postings/PostingsPage';
import { LinksPage } from '@/features/links/LinksPage';
import { SavedPage } from '@/features/recommendations/SavedPage';
import { MemoryPage } from '@/features/memory/MemoryPage';

const GraduationPage = lazy(() => import('@/features/graduation/GraduationPage'));
const AdminLayout = lazy(() => import('@/features/admin/AdminLayout'));
const ReportsTab = lazy(() => import('@/features/admin/ReportsTab'));
const MustKnowTab = lazy(() => import('@/features/admin/MustKnowTab'));
const AdminPostingsTab = lazy(() => import('@/features/admin/PostingsTab'));
const AdminLinksTab = lazy(() => import('@/features/admin/LinksTab'));
const MetricsTab = lazy(() => import('@/features/admin/MetricsTab'));

function Lazy({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <Workspace>
          <SkeletonRows rows={6} />
        </Workspace>
      }
    >
      {children}
    </Suspense>
  );
}

function RouteError() {
  const error = useRouteError();
  console.error(error);
  return (
    <div className="mx-auto mt-24 max-w-md px-6">
      <EmptyState
        title="화면을 그리지 못했어요"
        description="잠시 후 다시 시도해 주세요."
        action={
          <a href="/" className={buttonClass('primary')}>
            홈으로
          </a>
        }
      />
    </div>
  );
}

function NotFound() {
  return (
    <Workspace>
      <EmptyState
        title="찾는 화면이 없어요"
        action={
          <Link to="/" className={buttonClass('primary')}>
            홈으로
          </Link>
        }
      />
    </Workspace>
  );
}

const h = (title: RouteHandle['title']): RouteHandle => ({ title });

/** 라우트 (README 12.4). 시험에서도 같은 라우트를 메모리 라우터로 쓴다. */
export function createRoutes(adapter: AuthAdapter): RouteObject[] {
  return [
    {
      element: (
        <AuthProvider adapter={adapter}>
          <Outlet />
        </AuthProvider>
      ),
      errorElement: <RouteError />,
      hydrateFallbackElement: <FullPageLoading />,
      children: [
        { path: '/login', element: <LoginPage /> },
        {
          path: '/onboarding',
          element: (
            <RequireAuth mode="onboarding">
              <OnboardingPage />
            </RequireAuth>
          ),
        },
        {
          path: '/',
          element: (
            <RequireAuth>
              <AppLayout />
            </RequireAuth>
          ),
          children: [
            { index: true, element: <HomePage />, handle: h('홈') },
            {
              path: 'news/:category',
              element: <NewsPage />,
              handle: h(
                (p) =>
                  `학교 소식 · ${NOTICE_CATEGORY_LABEL[p.category as keyof typeof NOTICE_CATEGORY_LABEL] ?? ''}`,
              ),
            },
            {
              path: 'graduation',
              element: (
                <Lazy>
                  <GraduationPage />
                </Lazy>
              ),
              handle: h('졸업요건 자가 진단'),
            },
            { path: 'postings', element: <PostingsPage />, handle: h('인턴십·연구실') },
            { path: 'links', element: <LinksPage />, handle: h('바로가기') },
            { path: 'saved', element: <SavedPage />, handle: h('저장한 카드') },
            { path: 'memory', element: <MemoryPage />, handle: h('내 기억') },
            {
              path: 'admin',
              handle: h('관리자'),
              element: (
                <RequireAdmin>
                  <Lazy>
                    <AdminLayout />
                  </Lazy>
                </RequireAdmin>
              ),
              children: [
                { index: true, element: <Navigate to="reports" replace /> },
                {
                  path: 'reports',
                  element: (
                    <Lazy>
                      <ReportsTab />
                    </Lazy>
                  ),
                  handle: h('관리자 · 오류 신고·확인 작업'),
                },
                {
                  path: 'must-know',
                  element: (
                    <Lazy>
                      <MustKnowTab />
                    </Lazy>
                  ),
                  handle: h('관리자 · 꼭 알아야 할 것'),
                },
                {
                  path: 'postings',
                  element: (
                    <Lazy>
                      <AdminPostingsTab />
                    </Lazy>
                  ),
                  handle: h('관리자 · 공고'),
                },
                {
                  path: 'links',
                  element: (
                    <Lazy>
                      <AdminLinksTab />
                    </Lazy>
                  ),
                  handle: h('관리자 · 바로가기'),
                },
                {
                  path: 'metrics',
                  element: (
                    <Lazy>
                      <MetricsTab />
                    </Lazy>
                  ),
                  handle: h('관리자 · 지표'),
                },
              ],
            },
            { path: '*', element: <NotFound />, handle: h('찾을 수 없음') },
          ],
        },
      ],
    },
  ];
}
