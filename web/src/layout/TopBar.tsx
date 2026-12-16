import { LogOut, Menu, Settings, UserRound } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useAuth } from '@/auth/AuthProvider';
import { IconButton } from '@/components/Button';
import type { Me } from '@/api/types';
import { formatHomeDate } from '@/lib/time';

function ProfileMenu({ me }: { me: Me | undefined }) {
  const { signOut, session } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);
  const email = me?.email ?? session?.email ?? '';
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="프로필 메뉴"
        onClick={() => setOpen((v) => !v)}
        className="flex size-9 items-center justify-center rounded-full bg-green text-sub font-semibold text-on-green hover:bg-green-dk"
      >
        {email ? email[0].toUpperCase() : <UserRound className="size-4" />}
      </button>
      {open && (
        <div
          role="menu"
          className="absolute top-11 right-0 z-30 w-64 rounded-card border border-line bg-paper p-2 shadow-panel"
        >
          <div className="px-3 py-2">
            <p className="truncate text-body font-semibold text-green-dk">{email}</p>
            {me?.student_no && <p className="tabular text-sub text-ink">학번 {me.student_no}</p>}
          </div>
          <hr className="my-1 border-line" />
          <button
            type="button"
            role="menuitem"
            onClick={() => void signOut()}
            className="flex h-9 w-full items-center gap-2 rounded-control px-3 text-body text-green-dk hover:bg-green-50"
          >
            <LogOut className="size-4" aria-hidden />
            로그아웃
          </button>
        </div>
      )}
    </div>
  );
}

export function TopBar({
  title,
  isHome,
  me,
  onOpenSettings,
  onOpenMenu,
}: {
  title: string;
  isHome: boolean;
  me: Me | undefined;
  onOpenSettings: () => void;
  onOpenMenu: () => void;
}) {
  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-3 border-b border-line bg-cream/95 px-6 backdrop-blur">
      <IconButton label="메뉴 열기" className="lg:hidden" onClick={onOpenMenu}>
        <Menu className="size-5" />
      </IconButton>
      <h1 className="text-page font-semibold text-green-dk">{title}</h1>
      {isHome && <span className="text-sub text-ink">{formatHomeDate()}</span>}
      <div className="ml-auto flex items-center gap-2">
        <IconButton label="설정" onClick={onOpenSettings}>
          <Settings className="size-5" />
        </IconButton>
        <ProfileMenu me={me} />
      </div>
    </header>
  );
}
