import { ExternalLink as ExternalIcon, Pencil } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { useAdminPostings, usePatchPosting } from '@/api/queries';
import type { Posting, PostingCategory } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button, IconButton } from '@/components/Button';
import { Modal } from '@/components/Dialog';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { Panel } from '@/components/Panel';
import { SkeletonRows } from '@/components/Skeleton';
import { POSTING_CATEGORIES, POSTING_CATEGORY_LABEL, POSTING_STATUS_LABEL } from '@/lib/labels';
import { formatDate, isoToKstInput, kstLocalToIso } from '@/lib/time';

function EditModal({ p, onClose }: { p: Posting; onClose: () => void }) {
  const patch = usePatchPosting();
  const [f, setF] = useState({
    title: p.title,
    category: p.category,
    field: p.field ?? '',
    headcount: p.headcount ?? '',
    apply_method: p.apply_method ?? '',
    deadline: p.deadline ? isoToKstInput(p.deadline) : '',
  });
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) =>
    setF((v) => ({ ...v, [k]: e.target.value }));
  return (
    <Modal
      open
      onClose={onClose}
      title="공고 고치기"
      className="max-w-lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            취소
          </Button>
          <Button
            variant="primary"
            disabled={!f.title.trim()}
            loading={patch.isPending}
            onClick={() =>
              patch.mutate(
                {
                  id: p.posting_id,
                  body: {
                    title: f.title.trim(),
                    category: f.category as PostingCategory,
                    field: f.field || null,
                    headcount: f.headcount || null,
                    apply_method: f.apply_method || null,
                    deadline: f.deadline ? kstLocalToIso(f.deadline) : null,
                  },
                },
                {
                  onSuccess: () => (toast.success('공고를 고쳤어요'), onClose()),
                  onError: (e) => toast.error(errorMessage(e)),
                },
              )
            }
          >
            저장
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sub font-semibold">
          제목
          <input className="field font-normal" maxLength={200} value={f.title} onChange={set('title')} />
        </label>
        <label className="flex flex-col gap-1 text-sub font-semibold">
          분류
          <select className="field font-normal" value={f.category} onChange={set('category')}>
            {POSTING_CATEGORIES.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sub font-semibold">
          연구 분야
          <input className="field font-normal" value={f.field} onChange={set('field')} />
        </label>
        <label className="flex flex-col gap-1 text-sub font-semibold">
          인원
          <input className="field font-normal" value={f.headcount} onChange={set('headcount')} />
        </label>
        <label className="flex flex-col gap-1 text-sub font-semibold">
          지원 방법
          <textarea
            rows={3}
            className="field font-normal"
            value={f.apply_method}
            onChange={set('apply_method')}
          />
        </label>
        <label className="flex flex-col gap-1 text-sub font-semibold">
          마감일
          <input
            type="datetime-local"
            className="field font-normal"
            value={f.deadline}
            onChange={set('deadline')}
          />
        </label>
      </div>
    </Modal>
  );
}

/** 공고 탭: 내리기·되살리기, 분류·필드 고치기 (README 3.11-3). */
export default function PostingsTab() {
  const q = useAdminPostings();
  const patch = usePatchPosting();
  const [editing, setEditing] = useState<Posting | null>(null);
  if (q.isPending)
    return (
      <Panel>
        <SkeletonRows rows={6} />
      </Panel>
    );
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />;
  if (q.data.items.length === 0)
    return (
      <Panel>
        <EmptyState title="수집된 공고가 없어요" />
      </Panel>
    );
  return (
    <Panel title={`수집된 공고 ${q.data.items.length}건`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sub">
          <thead className="text-cap text-ink">
            <tr>
              <th className="py-2 font-semibold">상태</th>
              <th className="py-2 font-semibold">분류</th>
              <th className="py-2 font-semibold">제목</th>
              <th className="py-2 font-semibold">마감</th>
              <th className="py-2 font-semibold">수집</th>
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {q.data.items.map((p) => (
              <tr key={p.posting_id} className="border-t border-line">
                <td className="py-2">
                  <Badge tone={p.status === 'open' ? 'done' : p.status === 'removed' ? 'coral' : 'neutral'}>
                    {POSTING_STATUS_LABEL[p.status]}
                  </Badge>
                </td>
                <td className="py-2">{POSTING_CATEGORY_LABEL[p.category]}</td>
                <td className="max-w-[320px] py-2">
                  <span className="flex items-center gap-1">
                    <span className="truncate font-semibold">{p.title}</span>
                    <ExternalLink
                      href={p.source_url}
                      aria-label={`${p.title} 원문`}
                      className="text-ink hover:text-green"
                    >
                      <ExternalIcon className="size-3.5" />
                    </ExternalLink>
                  </span>
                </td>
                <td className="tabular py-2">{p.deadline ? formatDate(p.deadline) : '—'}</td>
                <td className="tabular py-2 text-ink">{formatDate(p.fetched_at)}</td>
                <td className="py-2">
                  <span className="flex justify-end gap-1">
                    <IconButton label={`${p.title} 고치기`} onClick={() => setEditing(p)}>
                      <Pencil className="size-4" />
                    </IconButton>
                    {p.status === 'removed' ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => patch.mutate({ id: p.posting_id, body: { status: 'open' } })}
                      >
                        되살리기
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => patch.mutate({ id: p.posting_id, body: { status: 'removed' } })}
                      >
                        내리기
                      </Button>
                    )}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && <EditModal p={editing} onClose={() => setEditing(null)} />}
    </Panel>
  );
}
