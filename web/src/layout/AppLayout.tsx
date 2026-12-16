import { useState, type ReactNode } from 'react';
import { Outlet, useLocation, useMatches, useParams } from 'react-router';
import { useMe } from '@/api/queries';
import { SettingsDrawer } from '@/features/settings/SettingsDrawer';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

export type RouteHandle = { title?: string | ((params: Record<string, string | undefined>) => string) };

function usePageTitle(): string {
  const matches = useMatches();
  const params = useParams();
  for (let i = matches.length - 1; i >= 0; i--) {
    const h = matches[i].handle as RouteHandle | undefined;
    if (h?.title) return typeof h.title === 'function' ? h.title(params) : h.title;
  }
  return 'SKKEY';
}

/** 사이드바 248px(화면 높이 고정) + 상단 바 + 작업 공간(최대 1120px) (README 12.2). */
export function AppLayout() {
  const { data: me } = useMe();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const title = usePageTitle();
  const location = useLocation();
  const isHome = location.pathname === '/';
  const isAdmin = me?.role === 'admin';

  return (
    <div className="flex h-full">
      <aside className="hidden h-full w-[var(--sidebar-width)] shrink-0 lg:block">
        <Sidebar isAdmin={isAdmin} />
      </aside>
      {menuOpen && (
        <div className="fade-in fixed inset-0 z-40 bg-scrim lg:hidden" onMouseDown={() => setMenuOpen(false)}>
          <aside
            className="slide-in-left h-full w-[var(--sidebar-width)]"
            onMouseDown={(e) => e.stopPropagation()}
          >
            <Sidebar isAdmin={isAdmin} onNavigate={() => setMenuOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex h-full min-w-0 flex-1 flex-col overflow-y-auto" id="workspace">
        <TopBar
          title={title}
          isHome={isHome}
          me={me}
          onOpenSettings={() => setSettingsOpen(true)}
          onOpenMenu={() => setMenuOpen(true)}
        />
        <main className="w-full flex-1">
          <Outlet />
        </main>
      </div>
      <SettingsDrawer open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </div>
  );
}

export function Workspace({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`mx-auto w-full max-w-[var(--workspace-max)] px-6 py-6 ${className}`}>{children}</div>
  );
}
