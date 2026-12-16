import { GraduationCap, Pencil, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import {
  useDeleteAccount,
  useDeleteMemory,
  useInterests,
  useMe,
  useMemory,
  usePatchMemory,
} from '@/api/queries';
import type { MemoryItem, TaskKind } from '@/api/types';
import { useAuth } from '@/auth/AuthProvider';
import { Badge } from '@/components/Badge';
import { Button, IconButton } from '@/components/Button';
import { ConfirmDialog } from '@/components/Dialog';
import { ErrorState } from '@/components/ErrorState';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { KindOrderList } from '@/features/settings/SettingsDrawer';
import { Workspace } from '@/layout/AppLayout';
import { cn } from '@/lib/cn';
import {
  KIND_LABEL,
  KIND_ORDER_DEFAULT,
  MEMORY_CATEGORIES,
  MEMORY_KEY_LABEL,
  MEMORY_SOURCE_LABEL,
} from '@/lib/labels';
import { formatDate } from '@/lib/time';

type Draft = { content: string; value: unknown };

function valueText(m: MemoryItem): string {
  if (m.key === 'kind_order' && Array.isArray(m.value))
    return (m.value as TaskKind[]).map((k) => KIND_LABEL[k] ?? k).join(' → ');
  if (m.key === 'interests' && Array.isArray(m.value)) return (m.value as string[]).join(', ');
  if (m.key === 'credits_per_semester' && m.value != null) return `${m.value}학점`;
  if (m.key === 'target_semester' && typeof m.value === 'string') {
    const [y, s] = m.value.split('-');
    return `${y}년 ${s}학기`;
  }
  if (m.key && (typeof m.value === 'string' || typeof m.value === 'number')) return String(m.value);
  return m.content;
}

function validate(m: MemoryItem, d: Draft): string | null {
  switch (m.key) {
    case 'student_no':
      return /^20\d{8}$/.test(String(d.value)) ? null : '학번은 20으로 시작하는 10자리 숫자예요';
    case 'target_semester':
      return /^\d{4}-[12]$/.test(String(d.value)) ? null : '예: 2030-1 (연도-학기)';
    case 'credits_per_semester': {
      const n = Number(d.value);
      return Number.isInteger(n) && n >= 1 && n <= 21 ? null : '1~21 사이 숫자로 적어 주세요';
    }
    case 'interests': {
      const a = d.value as string[];
      return a.length >= 1 && a.length <= 5 ? null : '관심 분야는 1~5개예요';
    }
    case 'kind_order':
      return null;
    default:
      return d.content.trim().length >= 1 && d.content.length <= 200 ? null : '1~200자로 적어 주세요';
  }
}

function InterestPicker({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const interests = useInterests();
  if (interests.isPending) return <SkeletonRows rows={1} />;
  if (interests.isError) return <ErrorState onRetry={() => void interests.refetch()} />;
  return (
    <div className="flex flex-wrap gap-1.5">
      {interests.data.interests.map((it) => {
        const on = value.includes(it);
        return (
          <button
            key={it}
            type="button"
            aria-pressed={on}
            disabled={!on && value.length >= 5}
            onClick={() => onChange(on ? value.filter((x) => x !== it) : [...value, it])}
            className={cn(
              'h-7 rounded-badge border px-2.5 text-cap font-semibold disabled:opacity-40',
              on
                ? 'border-green bg-green text-on-green'
                : 'border-line bg-paper text-green-dk hover:bg-green-50',
            )}
          >
            {it}
          </button>
        );
      })}
    </div>
  );
}

function Editor({ m, draft, setDraft }: { m: MemoryItem; draft: Draft; setDraft: (d: Draft) => void }) {
  const label = MEMORY_KEY_LABEL[m.key ?? ''] ?? '내용';
  switch (m.key) {
    case 'student_no':
      return (
        <input
          aria-label={label}
          inputMode="numeric"
          maxLength={10}
          className="field tabular max-w-56"
          value={String(draft.value ?? '')}
          onChange={(e) => setDraft({ ...draft, value: e.target.value.replace(/\D/g, '') })}
        />
      );
    case 'target_semester':
      return (
        <input
          aria-label={label}
          placeholder="2030-1"
          className="field tabular max-w-40"
          value={String(draft.value ?? '')}
          onChange={(e) => setDraft({ ...draft, value: e.target.value.trim() })}
        />
      );
    case 'credits_per_semester':
      return (
        <input
          aria-label={label}
          type="number"
          min={1}
          max={21}
          className="field tabular max-w-28"
          value={String(draft.value ?? '')}
          onChange={(e) => setDraft({ ...draft, value: e.target.value === '' ? '' : Number(e.target.value) })}
        />
      );
    case 'interests':
      return (
        <InterestPicker
          value={(draft.value as string[]) ?? []}
          onChange={(v) => setDraft({ ...draft, value: v })}
        />
      );
    case 'kind_order':
      return (
        <div className="max-w-sm">
          <KindOrderList
            value={draft.value as TaskKind[]}
            onChange={(v) => setDraft({ ...draft, value: v })}
          />
        </div>
      );
    default:
      return (
        <textarea
          aria-label={label}
          rows={2}
          maxLength={200}
          className="field"
          value={draft.content}
          onChange={(e) => setDraft({ ...draft, content: e.target.value })}
        />
      );
  }
}

function initialDraft(m: MemoryItem): Draft {
  let value = m.value;
  if (m.key === 'kind_order' && !Array.isArray(value)) value = KIND_ORDER_DEFAULT;
  if (m.key === 'interests' && !Array.isArray(value)) value = [];
  return { content: m.content, value };
}

function MemoryRow({ m }: { m: MemoryItem }) {
  const patch = usePatchMemory();
  const del = useDeleteMemory();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Draft>(() => initialDraft(m));
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const keyLabel = m.key ? MEMORY_KEY_LABEL[m.key] : null;

  const save = () => {
    const v = validate(m, draft);
    if (v) return setError(v);
    setError(null);
    const body = m.key
      ? { value: m.key === 'credits_per_semester' ? Number(draft.value) : draft.value }
      : { content: draft.content.trim() };
    patch.mutate(
      { id: m.memory_id, body },
      {
        onSuccess: () => {
          setEditing(false);
          toast.success('기억을 고쳤어요');
        },
        onError: (e) => setError(errorMessage(e)),
      },
    );
  };

  return (
    <li className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0" data-testid="memory-row">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          {keyLabel && <p className="text-cap font-semibold text-ink">{keyLabel}</p>}
          {!editing && <p className="break-words text-green-dk">{valueText(m)}</p>}
        </div>
        <Badge tone="neutral">{MEMORY_SOURCE_LABEL[m.source]}</Badge>
        <span className="tabular w-20 shrink-0 text-right text-cap text-ink">{formatDate(m.updated_at)}</span>
        <span className="flex w-16 shrink-0 justify-end">
          {m.editable && !editing && (
            <IconButton
              label={`${keyLabel ?? m.content} 고치기`}
              onClick={() => {
                setDraft(initialDraft(m));
                setEditing(true);
              }}
            >
              <Pencil className="size-4" />
            </IconButton>
          )}
          {m.deletable && (
            <IconButton label={`${keyLabel ?? m.content} 지우기`} onClick={() => setConfirm(true)}>
              <Trash2 className="size-4" />
            </IconButton>
          )}
        </span>
      </div>
      {editing && (
        <div className="flex flex-col gap-2 rounded-card bg-cream/60 p-3">
          <Editor m={m} draft={draft} setDraft={setDraft} />
          {m.key === 'student_no' && (
            <p className="text-cap text-ink">학번을 고치면 입학년도도 다시 계산해요.</p>
          )}
          {error && (
            <p role="alert" className="text-cap text-coral-ink">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              취소
            </Button>
            <Button size="sm" variant="primary" loading={patch.isPending} onClick={save}>
              저장
            </Button>
          </div>
        </div>
      )}
      <ConfirmDialog
        open={confirm}
        title="이 기억을 지울까요?"
        description="지운 기억은 다음 추천과 진단부터 쓰이지 않아요."
        confirmLabel="지우기"
        danger
        onCancel={() => setConfirm(false)}
        onConfirm={() => {
          setConfirm(false);
          del.mutate(m.memory_id);
        }}
      />
    </li>
  );
}

function DangerZone() {
  const { data: me } = useMe();
  const { signOut } = useAuth();
  const remove = useDeleteAccount();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState('');
  const email = me?.email ?? '';
  const matches = typed.trim().toLowerCase() === email.toLowerCase() && email !== '';

  return (
    <section aria-labelledby="danger-title" className="rounded-panel border border-coral/50 bg-paper p-5">
      <h2 id="danger-title" className="text-title font-semibold text-coral-ink">
        위험 구역
      </h2>
      <p className="mt-1 text-sub text-ink">
        탈퇴하면 내 기억, 할 일, i-Campus 연결, 이수 내역, 로드맵, 추천 카드, 대화, 신고가 모두 지워지고
        되돌릴 수 없어요. 백업에 남은 데이터는 7일 뒤 사라져요.
      </p>
      <Button variant="danger" className="mt-3" onClick={() => setOpen(true)}>
        탈퇴
      </Button>
      <ConfirmDialog
        open={open}
        title="정말 탈퇴할까요?"
        description="계속하려면 아래 칸에 이메일을 다시 입력해 주세요."
        confirmLabel="탈퇴"
        danger
        confirmDisabled={!matches}
        loading={remove.isPending}
        onCancel={() => {
          setOpen(false);
          setTyped('');
        }}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setOpen(false);
              toast.success('탈퇴했어요. 그동안 고마웠어요');
              void signOut();
            },
            onError: (e) => toast.error(errorMessage(e)),
          })
        }
      >
        <div className="mt-3 flex flex-col gap-1">
          <label htmlFor="confirm-email" className="text-sub font-semibold">
            이메일 <span className="font-normal text-ink">({email})</span>
          </label>
          <input
            id="confirm-email"
            data-autofocus
            className="field"
            autoComplete="off"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
          />
        </div>
      </ConfirmDialog>
    </section>
  );
}

/** 내 기억 `/memory` (README 3.10, 12.4). */
export function MemoryPage() {
  const q = useMemory();
  return (
    <Workspace>
      <div className="flex flex-col gap-4">
        <p className="text-sub text-ink">
          SKKEY가 기억하는 정보예요. 본인과 본인의 Agent만 읽고, 언제든 고치거나 지울 수 있어요.
        </p>
        {q.isPending ? (
          <>
            {MEMORY_CATEGORIES.slice(0, 3).map((c) => (
              <Panel key={c.id} title={c.label}>
                <SkeletonRows rows={2} />
              </Panel>
            ))}
          </>
        ) : q.isError ? (
          <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />
        ) : (
          <>
            <Link
              to="/graduation"
              className="flex items-center gap-2 rounded-card border border-line bg-paper px-4 py-3 text-body shadow-panel hover:bg-green-50/60"
            >
              <GraduationCap className="size-4 text-green" aria-hidden />
              <span className="tabular">
                이수 내역 {q.data.transcript_summary.courses}과목·{q.data.transcript_summary.credits}학점
              </span>
              <span className="ml-auto font-semibold text-green">졸업요건 화면에서 고치기</span>
            </Link>
            {MEMORY_CATEGORIES.map((c) => {
              const items = q.data.items.filter((m) => m.category === c.id);
              return (
                <Panel key={c.id} title={c.label} meta={c.description} id={`memory-${c.id}`}>
                  {items.length === 0 ? (
                    <p className="py-2 text-sub text-ink">아직 기억한 것이 없어요.</p>
                  ) : (
                    <ul>
                      {items.map((m) => (
                        <MemoryRow key={m.memory_id} m={m} />
                      ))}
                    </ul>
                  )}
                </Panel>
              );
            })}
          </>
        )}
        <DangerZone />
      </div>
    </Workspace>
  );
}
