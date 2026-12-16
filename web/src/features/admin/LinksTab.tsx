import { ArrowDown, ArrowUp, Check, Pencil, Plus, Trash2, X } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { useAdminLinks, useCreateLink, useDeleteLink, usePatchLink } from '@/api/queries';
import type { LinkItem } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button, IconButton } from '@/components/Button';
import { ConfirmDialog } from '@/components/Dialog';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { cn } from '@/lib/cn';
import { formatDateTime } from '@/lib/time';

const URL_RE = /^https?:\/\//;

function Row({ l, prev, next }: { l: LinkItem; prev?: LinkItem; next?: LinkItem }) {
  const patch = usePatchLink();
  const del = useDeleteLink();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(l.name);
  const [url, setUrl] = useState(l.url);
  const [confirm, setConfirm] = useState(false);
  const broken = l.is_alive === false;
  const swap = (other: LinkItem) => {
    patch.mutate({ id: l.link_id, body: { sort_order: other.sort_order } });
    patch.mutate({ id: other.link_id, body: { sort_order: l.sort_order } });
  };
  return (
    <tr className={cn('border-t border-line', broken && 'bg-coral-50')} data-testid="admin-link-row">
      <td className="py-2 pl-2">
        <span className="flex">
          <IconButton label={`${l.name} 위로`} disabled={!prev} onClick={() => prev && swap(prev)}>
            <ArrowUp className="size-3.5" />
          </IconButton>
          <IconButton label={`${l.name} 아래로`} disabled={!next} onClick={() => next && swap(next)}>
            <ArrowDown className="size-3.5" />
          </IconButton>
        </span>
      </td>
      {editing ? (
        <>
          <td className="py-2 pr-2">
            <input
              aria-label="이름"
              className="field h-8 px-2 text-sub"
              maxLength={60}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </td>
          <td className="py-2 pr-2">
            <input
              aria-label="주소"
              className="field h-8 px-2 text-sub"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              aria-invalid={!URL_RE.test(url) || undefined}
            />
          </td>
        </>
      ) : (
        <>
          <td className="py-2 pr-2 font-semibold">{l.name}</td>
          <td className="max-w-[280px] truncate py-2 pr-2 text-ink">{l.url}</td>
        </>
      )}
      <td className="py-2 pr-2">
        {l.is_alive === null ? (
          <Badge tone="neutral">미점검</Badge>
        ) : broken ? (
          <Badge tone="overdue">끊김</Badge>
        ) : (
          <Badge tone="done">정상</Badge>
        )}
      </td>
      <td className="tabular py-2 pr-2 text-cap text-ink">
        {l.last_checked_at ? formatDateTime(l.last_checked_at) : '—'}
      </td>
      <td className="py-2 pr-2">
        <span className="flex justify-end gap-1">
          {editing ? (
            <>
              <IconButton
                label="저장"
                disabled={!name.trim() || !URL_RE.test(url)}
                onClick={() =>
                  patch.mutate(
                    { id: l.link_id, body: { name: name.trim(), url: url.trim() } },
                    { onSuccess: () => setEditing(false), onError: (e) => toast.error(errorMessage(e)) },
                  )
                }
              >
                <Check className="size-4" />
              </IconButton>
              <IconButton label="취소" onClick={() => (setEditing(false), setName(l.name), setUrl(l.url))}>
                <X className="size-4" />
              </IconButton>
            </>
          ) : (
            <IconButton label={`${l.name} 고치기`} onClick={() => setEditing(true)}>
              <Pencil className="size-4" />
            </IconButton>
          )}
          <IconButton label={`${l.name} 지우기`} onClick={() => setConfirm(true)}>
            <Trash2 className="size-4" />
          </IconButton>
        </span>
        <ConfirmDialog
          open={confirm}
          title="바로가기를 지울까요?"
          description={`“${l.name}”을(를) 지웁니다.`}
          confirmLabel="지우기"
          danger
          onCancel={() => setConfirm(false)}
          onConfirm={() => {
            setConfirm(false);
            del.mutate(l.link_id);
          }}
        />
      </td>
    </tr>
  );
}

function AddForm({ nextOrder }: { nextOrder: number }) {
  const create = useCreateLink();
  const [name, setName] = useState('');
  const [url, setUrl] = useState('https://');
  const valid = name.trim().length > 0 && URL_RE.test(url) && url.length > 8;
  return (
    <form
      aria-label="바로가기 추가"
      className="flex flex-wrap items-center gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        create.mutate(
          { name: name.trim(), url: url.trim(), sort_order: nextOrder },
          {
            onSuccess: () => {
              setName('');
              setUrl('https://');
              toast.success('바로가기를 추가했어요');
            },
            onError: (e) => toast.error(errorMessage(e)),
          },
        );
      }}
    >
      <input
        aria-label="새 바로가기 이름"
        placeholder="이름"
        maxLength={60}
        className="field w-48"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <input
        aria-label="새 바로가기 주소"
        placeholder="https://"
        className="field min-w-64 flex-1"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
      />
      <Button
        type="submit"
        variant="primary"
        icon={<Plus className="size-4" />}
        disabled={!valid}
        loading={create.isPending}
      >
        추가
      </Button>
    </form>
  );
}

/** 바로가기 탭: 추가·고치기·지우기·순서, 마지막 점검 결과, 끊긴 링크 강조 (README 3.11-4). */
export default function LinksTab() {
  const q = useAdminLinks();
  if (q.isPending)
    return (
      <Panel>
        <SkeletonRows rows={6} />
      </Panel>
    );
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />;
  const items = [...q.data.items].sort((a, b) => a.sort_order - b.sort_order);
  const broken = items.filter((l) => l.is_alive === false).length;
  return (
    <div className="flex flex-col gap-4">
      <Panel title="바로가기 추가">
        <AddForm nextOrder={(items.at(-1)?.sort_order ?? 0) + 1} />
      </Panel>
      <Panel
        title={`바로가기 ${items.length}개`}
        meta={broken > 0 ? <span className="text-coral-ink">끊긴 링크 {broken}개</span> : '모두 정상'}
      >
        {items.length === 0 ? (
          <EmptyState title="등록된 바로가기가 없어요" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sub">
              <thead className="text-cap text-ink">
                <tr>
                  <th className="w-20 py-2 pl-2 font-semibold">순서</th>
                  <th className="py-2 font-semibold">이름</th>
                  <th className="py-2 font-semibold">주소</th>
                  <th className="py-2 font-semibold">점검</th>
                  <th className="py-2 font-semibold">마지막 점검</th>
                  <th className="py-2" />
                </tr>
              </thead>
              <tbody>
                {items.map((l, i) => (
                  <Row key={l.link_id} l={l} prev={items[i - 1]} next={items[i + 1]} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
