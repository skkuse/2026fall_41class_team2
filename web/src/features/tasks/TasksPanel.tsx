import { zodResolver } from '@hookform/resolvers/zod';
import { ChevronRight, ExternalLink as ExternalIcon, Link2, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { toast } from 'sonner';
import { z } from 'zod';
import { errorMessage } from '@/api/errors';
import {
  useAcceptCandidate,
  useCandidates,
  useConnectIcs,
  useCreateTask,
  useDeleteTask,
  useDisconnectIcs,
  useDismissCandidate,
  usePatchTaskMinutes,
  useToggleTask,
} from '@/api/queries';
import type { HomeResponse, Task, TaskKind } from '@/api/types';
import { StateBadge } from '@/components/Badge';
import { Button, IconButton } from '@/components/Button';
import { DateText, RemainingText } from '@/components/DateText';
import { ConfirmDialog, Modal } from '@/components/Dialog';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { KindIcon } from '@/components/KindIcon';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { cn } from '@/lib/cn';
import { DEFAULT_MINUTES, KIND_LABEL, KIND_ORDER_DEFAULT } from '@/lib/labels';
import { formatDateTime, formatRelative, formatShortDate, kstInputToIso, kstToday } from '@/lib/time';

/* ───────── 예상 시간 고치기 ───────── */

export function MinutesEditor({ task }: { task: Task }) {
  const patch = usePatchTaskMinutes();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(String(task.estimated_minutes));

  const commit = () => {
    const n = Number(value);
    setEditing(false);
    if (!Number.isInteger(n) || n < 5 || n > 600 || n === task.estimated_minutes) {
      setValue(String(task.estimated_minutes));
      return;
    }
    patch.mutate({ taskId: task.task_id, minutes: n });
  };

  if (!editing)
    return (
      <button
        type="button"
        onClick={() => {
          setValue(String(task.estimated_minutes));
          setEditing(true);
        }}
        aria-label={`${task.title} 예상 시간 ${task.estimated_minutes}분, 고치기`}
        className="tabular h-6 rounded-md px-1.5 text-cap text-ink hover:bg-green-50 hover:text-green-dk"
      >
        {patch.isPending ? Number(value) : task.estimated_minutes}분
      </button>
    );
  return (
    <span className="flex items-center gap-1">
      <input
        autoFocus
        type="number"
        min={5}
        max={600}
        step={5}
        aria-label="예상 시간(분)"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') commit();
          if (e.key === 'Escape') {
            setValue(String(task.estimated_minutes));
            setEditing(false);
          }
        }}
        className="field tabular h-7 w-16 px-2 text-cap"
      />
      <span className="text-cap text-ink">분</span>
    </span>
  );
}

/* ───────── 할 일 행 ───────── */

export function TaskCheckbox({ task, className }: { task: Task; className?: string }) {
  const toggle = useToggleTask();
  // 누르는 즉시 체크 상태를 바꾸고(낙관적 갱신), 서버 값이 바뀌면 그 값을 따른다. 실패하면 캐시 롤백으로 되돌아간다.
  const serverDone = task.status === 'done';
  const [pending, setPending] = useState<{ value: boolean; base: boolean } | null>(null);
  const checked = pending && pending.base === serverDone ? pending.value : serverDone;
  return (
    <input
      type="checkbox"
      className={cn('size-4 shrink-0 cursor-pointer', className)}
      checked={checked}
      aria-label={`${task.title} 완료`}
      onChange={(e) => {
        const done = e.target.checked;
        setPending({ value: done, base: serverDone });
        toggle.mutate({ taskId: task.task_id, done }, { onError: () => setPending(null) });
      }}
    />
  );
}

function TaskRow({ task }: { task: Task }) {
  const del = useDeleteTask();
  const [confirm, setConfirm] = useState(false);
  const done = task.status === 'done';
  return (
    <li
      className="group flex items-center gap-3 border-b border-line py-2.5 last:border-b-0"
      data-testid="task-row"
    >
      <TaskCheckbox task={task} />
      <KindIcon kind={task.kind} />
      <div className="min-w-0 flex-1">
        <p className="truncate">
          <span className="strike-line font-semibold text-green-dk" data-done={done}>
            {task.title}
          </span>
          {task.course_name && <span className="text-sub text-ink"> · {task.course_name}</span>}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-2 text-sub">
        <DateText value={task.due_at} className="text-green-dk" />
        {!done && <RemainingText value={task.due_at} className="hidden xl:inline" />}
        <StateBadge state={task.display_state} />
        <MinutesEditor task={task} />
        {task.url ? (
          <ExternalLink
            href={task.url}
            aria-label={`${task.title} 출처`}
            className="text-ink hover:text-green"
          >
            <ExternalIcon className="size-4" />
          </ExternalLink>
        ) : (
          <span className="w-4" aria-hidden />
        )}
        {task.deletable ? (
          <IconButton label={`${task.title} 지우기`} className="size-7" onClick={() => setConfirm(true)}>
            <Trash2 className="size-3.5" />
          </IconButton>
        ) : (
          <span className="w-7" aria-hidden />
        )}
      </div>
      <ConfirmDialog
        open={confirm}
        title="할 일을 지울까요?"
        description={`“${task.title}”을(를) 지웁니다.`}
        confirmLabel="지우기"
        danger
        loading={del.isPending}
        onCancel={() => setConfirm(false)}
        onConfirm={() => del.mutate(task.task_id, { onSettled: () => setConfirm(false) })}
      />
    </li>
  );
}

/* ───────── 직접 추가 ───────── */

const addSchema = z
  .object({
    title: z.string().trim().min(1, '제목을 입력해 주세요').max(100, '제목은 100자 이하예요'),
    kind: z.enum(['lecture', 'quiz', 'assignment', 'exam', 'other']),
    date: z.string().min(1, '날짜를 골라 주세요'),
    time: z.string().min(1, '시각을 골라 주세요'),
    minutes: z
      .string()
      .refine(
        (v) => v === '' || (/^\d+$/.test(v) && Number(v) >= 5 && Number(v) <= 600),
        '5~600분으로 적어 주세요',
      ),
  })
  .refine((v) => !v.date || !v.time || new Date(kstInputToIso(v.date, v.time)).getTime() > Date.now(), {
    message: '마감은 지금 이후여야 해요',
    path: ['date'],
  });

type AddValues = z.infer<typeof addSchema>;

export function TaskAddForm({ onDone }: { onDone: () => void }) {
  const create = useCreateTask();
  const [serverError, setServerError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    control,
    formState: { errors },
  } = useForm<AddValues>({
    resolver: zodResolver(addSchema),
    defaultValues: { title: '', kind: 'assignment', date: kstToday(), time: '23:59', minutes: '' },
  });
  const kind = useWatch({ control, name: 'kind' }) as TaskKind;

  const onSubmit = handleSubmit((v) => {
    setServerError(null);
    create.mutate(
      {
        title: v.title.trim(),
        kind: v.kind,
        due_at: kstInputToIso(v.date, v.time),
        estimated_minutes: v.minutes ? Number(v.minutes) : null,
      },
      { onSuccess: onDone, onError: (e) => setServerError(errorMessage(e)) },
    );
  });

  const err =
    errors.title?.message ??
    errors.date?.message ??
    errors.time?.message ??
    errors.minutes?.message ??
    serverError;

  return (
    <form
      onSubmit={onSubmit}
      aria-label="할 일 직접 추가"
      className="mb-3 flex flex-col gap-2 rounded-card border border-line bg-cream/60 p-3"
      noValidate
    >
      <div className="flex flex-wrap gap-2">
        <input
          autoFocus
          aria-label="제목"
          placeholder="제목 (예: 자료구조 퀴즈 3)"
          maxLength={100}
          aria-invalid={!!errors.title || undefined}
          className="field min-w-48 flex-[2]"
          {...register('title')}
        />
        <select aria-label="종류" className="field w-24 flex-none" {...register('kind')}>
          {KIND_ORDER_DEFAULT.map((k) => (
            <option key={k} value={k}>
              {KIND_LABEL[k]}
            </option>
          ))}
        </select>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="date"
          aria-label="마감 날짜"
          min={kstToday()}
          className="field w-40 flex-none"
          {...register('date')}
        />
        <input type="time" aria-label="마감 시각" className="field w-28 flex-none" {...register('time')} />
        <input
          type="number"
          aria-label="예상 시간(분)"
          placeholder={`${DEFAULT_MINUTES[kind]}분`}
          min={5}
          max={600}
          className="field w-24 flex-none"
          {...register('minutes')}
        />
        <div className="ml-auto flex gap-2">
          <Button variant="ghost" size="sm" onClick={onDone}>
            취소
          </Button>
          <Button type="submit" variant="primary" size="sm" loading={create.isPending}>
            추가
          </Button>
        </div>
      </div>
      {err && (
        <p role="alert" className="text-cap text-coral-ink">
          {err}
        </p>
      )}
    </form>
  );
}

/* ───────── i-Campus 연동 ───────── */

const icsSchema = z.object({
  url: z
    .string()
    .trim()
    .refine(
      (v) => v.startsWith('https://') && v.includes('.ics'),
      'https://로 시작하고 .ics가 들어간 주소를 넣어 주세요',
    ),
});

export function IcsModal({
  open,
  onClose,
  connected,
  lastSyncedAt,
}: {
  open: boolean;
  onClose: () => void;
  connected: boolean;
  lastSyncedAt: string | null | undefined;
}) {
  const connect = useConnectIcs();
  const disconnect = useDisconnectIcs();
  const [confirm, setConfirm] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<{ url: string }>({ resolver: zodResolver(icsSchema), defaultValues: { url: '' } });

  const close = () => {
    reset();
    setServerError(null);
    onClose();
  };

  const onSubmit = handleSubmit(({ url }) => {
    setServerError(null);
    connect.mutate(url.trim(), {
      onSuccess: (r) => {
        close();
        toast.success(`i-Campus를 연동했어요. 일정 ${r.imported}개를 가져왔어요`);
      },
      onError: (e) => setServerError(errorMessage(e)),
    });
  });

  return (
    <>
      <Modal open={open && !confirm} onClose={close} title="i-Campus 연동">
        {connected ? (
          <div className="flex flex-col gap-4">
            <p className="text-body">
              i-Campus 일정이 연결되어 있어요. 매시간 과제·퀴즈·강의·시험을 할 일로 가져와요.
            </p>
            {lastSyncedAt && (
              <p className="text-sub text-ink">마지막 동기화 {formatDateTime(lastSyncedAt)}</p>
            )}
            <p className="text-cap text-ink">
              연결을 해제하면 i-Campus에서 온 미완료 할 일이 지워져요. 완료한 할 일은 완료율 기록을 위해
              남아요.
            </p>
            <Button variant="danger" className="self-end" onClick={() => setConfirm(true)}>
              연결 해제
            </Button>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
            <ol className="list-decimal space-y-1 pl-5 text-sub text-ink">
              <li>i-Campus에 로그인하고 왼쪽 메뉴에서 ‘캘린더’를 엽니다.</li>
              <li>오른쪽 아래 ‘캘린더 피드’를 누릅니다.</li>
              <li>나오는 주소를 복사해 아래 칸에 붙여 넣습니다.</li>
            </ol>
            <div className="flex flex-col gap-1">
              <label htmlFor="ics-url" className="text-sub font-semibold">
                일정 파일 주소
              </label>
              <input
                id="ics-url"
                placeholder="https://canvas.skku.edu/feeds/calendars/user_….ics"
                aria-invalid={!!errors.url || undefined}
                className="field"
                {...register('url')}
              />
              {(errors.url || serverError) && (
                <p role="alert" className="text-cap text-coral-ink">
                  {errors.url?.message ?? serverError}
                </p>
              )}
              <p className="text-cap text-ink">주소는 암호화해 저장하고 화면에 다시 보여주지 않아요.</p>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={close}>
                취소
              </Button>
              <Button type="submit" variant="primary" loading={connect.isPending}>
                연동
              </Button>
            </div>
          </form>
        )}
      </Modal>
      <ConfirmDialog
        open={confirm}
        title="i-Campus 연결을 해제할까요?"
        description="i-Campus에서 온 미완료 할 일이 지워져요."
        confirmLabel="연결 해제"
        danger
        loading={disconnect.isPending}
        onCancel={() => setConfirm(false)}
        onConfirm={() =>
          disconnect.mutate(undefined, {
            onSuccess: () => {
              setConfirm(false);
              close();
            },
            onSettled: () => setConfirm(false),
          })
        }
      />
    </>
  );
}

/* ───────── 공지에서 찾은 기한 ───────── */

function CandidatesSection({ count }: { count: number }) {
  const [open, setOpen] = useState(false);
  const list = useCandidates(open);
  const accept = useAcceptCandidate();
  const dismiss = useDismissCandidate();
  if (count === 0 && !open) return null;
  return (
    <div className="mt-3 border-t border-line pt-3">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 text-sub font-semibold text-green-dk hover:text-green"
      >
        <ChevronRight aria-hidden className={cn('size-4 transition-transform', open && 'rotate-90')} />
        공지에서 찾은 기한 {count}건
      </button>
      {open && (
        <div className="mt-2">
          {list.isPending ? (
            <SkeletonRows rows={2} />
          ) : list.isError ? (
            <ErrorState onRetry={() => void list.refetch()} />
          ) : list.data.length === 0 ? (
            <p className="py-2 text-sub text-ink">새로 찾은 기한이 없어요.</p>
          ) : (
            <ul className="flex flex-col">
              {list.data.map((c) => (
                <li
                  key={c.notice_id}
                  className="flex items-center gap-3 border-b border-line py-2 last:border-b-0"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{c.title}</p>
                    <p className="text-cap text-ink">{formatShortDate(c.deadline)}까지</p>
                  </div>
                  <ExternalLink
                    href={c.url}
                    aria-label={`${c.title} 원문`}
                    className="text-ink hover:text-green"
                  >
                    <ExternalIcon className="size-4" />
                  </ExternalLink>
                  <Button
                    size="sm"
                    variant="primary"
                    loading={accept.isPending && accept.variables === c.notice_id}
                    onClick={() => accept.mutate(c.notice_id)}
                  >
                    추가
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    loading={dismiss.isPending && dismiss.variables === c.notice_id}
                    onClick={() => dismiss.mutate(c.notice_id)}
                  >
                    거절
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

/* ───────── 할 일 칸 ───────── */

export function TasksPanel({
  section,
  candidates,
  onRetry,
}: {
  section: HomeResponse['tasks'];
  candidates: HomeResponse['candidates'];
  onRetry: () => void;
}) {
  const [adding, setAdding] = useState(false);
  const [icsOpen, setIcsOpen] = useState(false);
  const items = section.items ?? [];
  const doneCount = items.filter((t) => t.status === 'done').length;
  const connected = !!section.ics_connected;

  const meta =
    section.status === 'error' ? null : connected ? (
      <button
        type="button"
        onClick={() => setIcsOpen(true)}
        className="flex items-center gap-1 hover:text-green-dk"
      >
        <Link2 className="size-3.5" aria-hidden />
        {section.sync_error ? (
          <span className="text-coral-ink">
            마지막 동기화 {section.last_synced_at ? formatDateTime(section.last_synced_at) : '없음'} · 최근
            동기화 실패
          </span>
        ) : (
          <span>
            i-Campus 연동됨
            {section.last_synced_at ? ` · ${formatRelative(section.last_synced_at)} 동기화` : ''}
          </span>
        )}
      </button>
    ) : null;

  return (
    <Panel
      id="tasks"
      title={
        <>
          할 일{' '}
          {section.status !== 'error' && (
            <span className="tabular text-sub font-normal text-ink">
              ({doneCount}/{items.length})
            </span>
          )}
        </>
      }
      meta={meta}
      actions={
        section.status !== 'error' && (
          <Button
            size="sm"
            variant="secondary"
            icon={<Plus className="size-3.5" />}
            onClick={() => setAdding((v) => !v)}
          >
            추가
          </Button>
        )
      }
    >
      {section.status === 'error' ? (
        <ErrorState onRetry={onRetry} />
      ) : (
        <>
          {!connected && (
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-card bg-amber-50 px-4 py-2.5 text-sub text-amber-ink">
              <span>i-Campus를 연동하면 과제·퀴즈가 자동으로 들어와요</span>
              <Button size="sm" variant="secondary" onClick={() => setIcsOpen(true)}>
                연동하기
              </Button>
            </div>
          )}
          {adding && <TaskAddForm onDone={() => setAdding(false)} />}
          {items.length === 0 ? (
            <EmptyState
              title="지금 챙길 할 일이 없어요"
              description="i-Campus를 연동하거나 직접 추가해 보세요."
            />
          ) : (
            <ul aria-label="할 일 목록" className="max-h-[520px] overflow-y-auto pr-1">
              {items.map((t) => (
                <TaskRow key={t.task_id} task={t} />
              ))}
            </ul>
          )}
          {candidates.status === 'error' ? (
            <p className="mt-3 text-cap text-coral-ink">공지에서 찾은 기한을 불러오지 못했어요</p>
          ) : (
            <CandidatesSection count={candidates.count ?? 0} />
          )}
        </>
      )}
      <IcsModal
        open={icsOpen}
        onClose={() => setIcsOpen(false)}
        connected={connected}
        lastSyncedAt={section.last_synced_at}
      />
    </Panel>
  );
}
