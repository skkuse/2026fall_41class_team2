import { NavLink, Outlet } from 'react-router';
import { Workspace } from '@/layout/AppLayout';
import { cn } from '@/lib/cn';

const TABS = [
  { to: '/admin/reports', label: '오류 신고·확인 작업' },
  { to: '/admin/must-know', label: '꼭 알아야 할 것' },
  { to: '/admin/postings', label: '공고' },
  { to: '/admin/links', label: '바로가기' },
  { to: '/admin/metrics', label: '지표' },
];

/** 관리자 `/admin/*`: 탭 다섯 개 (README 3.11). */
export default function AdminLayout() {
  return (
    <Workspace>
      <nav aria-label="관리자 탭" className="mb-5 flex flex-wrap gap-1 border-b border-line pb-3">
        {TABS.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            className={({ isActive }) =>
              cn(
                'h-8 rounded-control px-3 text-sub leading-8 font-semibold transition-colors',
                isActive ? 'bg-green-50 text-green-dk' : 'text-ink hover:bg-green-50/60',
              )
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </Workspace>
  );
}
