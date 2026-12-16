import {
  Bookmark,
  Brain,
  ChevronDown,
  GraduationCap,
  Home,
  Link2,
  LogOut,
  Megaphone,
  Microscope,
  ShieldCheck,
  type LucideIcon,
} from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { NavLink, useLocation } from 'react-router';
import { useAuth } from '@/auth/AuthProvider';
import { KeyMark } from '@/components/Logo';
import { cn } from '@/lib/cn';
import { NOTICE_CATEGORIES } from '@/lib/labels';

const ADMIN_TABS = [
  { to: '/admin/reports', label: '오류 신고·확인 작업' },
  { to: '/admin/must-know', label: '꼭 알아야 할 것' },
  { to: '/admin/postings', label: '공고' },
  { to: '/admin/links', label: '바로가기' },
  { to: '/admin/metrics', label: '지표' },
];

function itemClass(active: boolean, sub = false) {
  return cn(
    'relative flex items-center gap-2.5 rounded-control px-3 text-body transition-colors',
    sub ? 'h-8 pl-10 text-sub' : 'h-9',
    active
      ? 'bg-green-dk font-semibold text-on-green before:absolute before:top-1.5 before:bottom-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-amber'
      : 'text-on-green/85 hover:bg-green-dk/60 hover:text-on-green',
  );
}

function Item({
  to,
  icon: Icon,
  children,
  end,
  onNavigate,
}: {
  to: string;
  icon: LucideIcon;
  children: ReactNode;
  end?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <NavLink to={to} end={end} onClick={onNavigate} className={({ isActive }) => itemClass(isActive)}>
      <Icon aria-hidden className="size-4 shrink-0" />
      {children}
    </NavLink>
  );
}

export function Sidebar({ isAdmin, onNavigate }: { isAdmin: boolean; onNavigate?: () => void }) {
  const { signOut } = useAuth();
  const location = useLocation();
  const [newsOpen, setNewsOpen] = useState(true);
  const inNews = location.pathname.startsWith('/news');
  const inAdmin = location.pathname.startsWith('/admin');

  return (
    <nav aria-label="주 메뉴" className="flex h-full flex-col bg-green text-on-green">
      <NavLink
        to="/"
        onClick={onNavigate}
        className="flex items-center gap-2 px-5 pt-6 pb-5"
        aria-label="SKKEY 홈"
      >
        <KeyMark className="h-6" />
        <span className="text-[20px] font-extrabold tracking-tight text-on-green">SKKEY</span>
      </NavLink>
      <div className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 pb-4">
        <Item to="/" icon={Home} end onNavigate={onNavigate}>
          홈
        </Item>
        <button
          type="button"
          aria-expanded={newsOpen}
          onClick={() => setNewsOpen((v) => !v)}
          className={cn(itemClass(false), inNews && !newsOpen && 'font-semibold text-on-green')}
        >
          <Megaphone aria-hidden className="size-4 shrink-0" />
          학교 소식
          <ChevronDown
            aria-hidden
            className={cn('ml-auto size-4 transition-transform', !newsOpen && '-rotate-90')}
          />
        </button>
        {newsOpen &&
          NOTICE_CATEGORIES.map((c) => (
            <NavLink
              key={c.id}
              to={`/news/${c.id}`}
              onClick={onNavigate}
              className={({ isActive }) => itemClass(isActive, true)}
            >
              {c.label}
            </NavLink>
          ))}
        <hr className="my-2 border-on-green/15" />
        <Item to="/graduation" icon={GraduationCap} onNavigate={onNavigate}>
          졸업요건 자가 진단
        </Item>
        <Item to="/postings" icon={Microscope} onNavigate={onNavigate}>
          인턴십·연구실
        </Item>
        <Item to="/links" icon={Link2} onNavigate={onNavigate}>
          바로가기
        </Item>
        <Item to="/saved" icon={Bookmark} onNavigate={onNavigate}>
          저장한 카드
        </Item>
        <Item to="/memory" icon={Brain} onNavigate={onNavigate}>
          내 기억
        </Item>
        <hr className="my-2 border-on-green/15" />
        {isAdmin && (
          <>
            <Item to="/admin" icon={ShieldCheck} onNavigate={onNavigate}>
              관리자
            </Item>
            {inAdmin &&
              ADMIN_TABS.map((t) => (
                <NavLink
                  key={t.to}
                  to={t.to}
                  onClick={onNavigate}
                  className={({ isActive }) => itemClass(isActive, true)}
                >
                  {t.label}
                </NavLink>
              ))}
          </>
        )}
        <button type="button" onClick={() => void signOut()} className={itemClass(false)}>
          <LogOut aria-hidden className="size-4 shrink-0" />
          로그아웃
        </button>
      </div>
    </nav>
  );
}
