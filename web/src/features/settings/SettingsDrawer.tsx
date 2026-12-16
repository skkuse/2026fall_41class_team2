import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { ArrowDown, ArrowUp, GripVertical } from 'lucide-react';
import { useIsMutating } from '@tanstack/react-query';
import { useState } from 'react';
import { errorMessage } from '@/api/errors';
import { useMe, useSaveSettings } from '@/api/queries';
import type { SettingsResponse, TaskKind } from '@/api/types';
import { Badge } from '@/components/Badge';
import { Button, IconButton } from '@/components/Button';
import { Drawer } from '@/components/Dialog';
import { ErrorState } from '@/components/ErrorState';
import { KindIcon } from '@/components/KindIcon';
import { SkeletonRows } from '@/components/Skeleton';
import { cn } from '@/lib/cn';
import { KIND_LABEL, KIND_ORDER_DEFAULT } from '@/lib/labels';

export const SETTINGS_FALLBACK = '지금은 글을 해석하지 못해 원문 그대로 저장했어요';
const MAX_TEXT = 500;

function SortableKind({
  kind,
  index,
  count,
  onMove,
}: {
  kind: TaskKind;
  index: number;
  count: number;
  onMove: (from: number, to: number) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: kind });
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(
        'flex h-11 items-center gap-2 rounded-control border border-line bg-paper px-2',
        isDragging && 'z-10 shadow-panel',
      )}
    >
      <button
        type="button"
        aria-label={`${KIND_LABEL[kind]} 끌어서 옮기기`}
        className="flex size-7 cursor-grab items-center justify-center rounded-md text-ink hover:bg-green-50 active:cursor-grabbing"
        {...attributes}
        {...listeners}
      >
        <GripVertical className="size-4" />
      </button>
      <span className="tabular w-4 text-sub text-ink">{index + 1}</span>
      <KindIcon kind={kind} />
      <span className="font-semibold">{KIND_LABEL[kind]}</span>
      <span className="ml-auto flex">
        <IconButton
          label={`${KIND_LABEL[kind]} 위로`}
          disabled={index === 0}
          onClick={() => onMove(index, index - 1)}
        >
          <ArrowUp className="size-4" />
        </IconButton>
        <IconButton
          label={`${KIND_LABEL[kind]} 아래로`}
          disabled={index === count - 1}
          onClick={() => onMove(index, index + 1)}
        >
          <ArrowDown className="size-4" />
        </IconButton>
      </span>
    </li>
  );
}

/** 종류 순서 정렬 목록: 드래그(또는 위·아래 버튼). 내 기억 화면에서도 쓴다. */
export function KindOrderList({ value, onChange }: { value: TaskKind[]; onChange: (v: TaskKind[]) => void }) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const move = (from: number, to: number) => onChange(arrayMove(value, from, to));
  const onDragEnd = (e: DragEndEvent) => {
    if (!e.over || e.active.id === e.over.id) return;
    move(value.indexOf(e.active.id as TaskKind), value.indexOf(e.over.id as TaskKind));
  };
  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
      <SortableContext items={value} strategy={verticalListSortingStrategy}>
        <ol aria-label="종류 순서" className="flex flex-col gap-1.5">
          {value.map((k, i) => (
            <SortableKind key={k} kind={k} index={i} count={value.length} onMove={move} />
          ))}
        </ol>
      </SortableContext>
    </DndContext>
  );
}

function SettingsForm({
  initialOrder,
  initialText,
  onSaved,
}: {
  initialOrder: TaskKind[];
  initialText: string;
  onSaved: () => void;
}) {
  const save = useSaveSettings();
  const [order, setOrder] = useState<TaskKind[]>(initialOrder);
  const [text, setText] = useState(initialText);
  const [result, setResult] = useState<SettingsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const over = text.length > MAX_TEXT;

  const submit = () => {
    setError(null);
    setResult(null);
    save.mutate(
      { kind_order: order, settings_text: text.trim() ? text.trim() : null },
      {
        onSuccess: (r) => {
          setResult(r);
          onSaved();
        },
        onError: (e) => setError(errorMessage(e)),
      },
    );
  };

  return (
    <form
      id="settings-form"
      className="flex flex-col gap-8"
      onSubmit={(e) => {
        e.preventDefault();
        if (!over) submit();
      }}
    >
      <section className="flex flex-col gap-2" aria-labelledby="order-title">
        <h3 id="order-title" className="text-title font-semibold">
          오늘의 플랜 순서
        </h3>
        <p className="text-sub text-ink">마감이 같은 날이면 이 순서로 먼저 보여줘요.</p>
        <KindOrderList value={order} onChange={setOrder} />
      </section>
      <section className="flex flex-col gap-2" aria-labelledby="pref-title">
        <h3 id="pref-title" className="text-title font-semibold">
          추천에 바라는 점
        </h3>
        <p className="text-sub text-ink">이 글은 추천에만 쓰고 오늘의 플랜에는 쓰지 않아요.</p>
        <textarea
          aria-label="추천에 바라는 점"
          rows={5}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="예: 동아리는 개발 동아리만 보여 줘"
          aria-invalid={over || undefined}
          className="field"
        />
        <p className={cn('tabular self-end text-cap', over ? 'text-coral-ink' : 'text-ink')}>
          {MAX_TEXT - text.length >= 0
            ? `${MAX_TEXT - text.length}자 남음`
            : `${text.length - MAX_TEXT}자 넘음`}
        </p>
      </section>
      {save.isPending && (
        <p role="status" className="rounded-card bg-green-50 px-4 py-3 text-sub text-green-dk">
          저장하고 글을 해석하는 중이에요. 최대 20초 걸릴 수 있어요.
        </p>
      )}
      {error && <ErrorState message={error} />}
      {result && (
        <section
          aria-label="해석 결과"
          className="flex flex-col gap-2 rounded-card border border-line bg-paper p-4"
        >
          <p className="text-sub font-semibold text-green-dk">저장했어요. 추천 카드를 다시 만들고 있어요.</p>
          {result.fallback ? (
            <p className="text-sub text-amber-ink">{SETTINGS_FALLBACK}</p>
          ) : result.interpreted ? (
            <div className="flex flex-wrap gap-1.5">
              {result.interpreted.preferences.map((p) => (
                <Badge key={`p-${p}`} tone="green">
                  {p}
                </Badge>
              ))}
              {result.interpreted.facts.map((f) => (
                <Badge key={`f-${f}`} tone="amber">
                  기억: {f}
                </Badge>
              ))}
              {result.interpreted.preferences.length + result.interpreted.facts.length === 0 && (
                <p className="text-sub text-ink">글에서 추천에 반영할 내용을 찾지 못했어요.</p>
              )}
            </div>
          ) : null}
        </section>
      )}
    </form>
  );
}

/** 설정 서랍(⚙): 종류 순서 + 추천에 바라는 점 (README 3.5-8, 12.4). */
export function SettingsDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const me = useMe(open);
  const [formKey, setFormKey] = useState(0);
  const saving = useIsMutating({ mutationKey: ['settings'] }) > 0;

  const close = () => {
    onClose();
    setFormKey((k) => k + 1);
  };

  return (
    <Drawer
      open={open}
      onClose={close}
      title="설정"
      footer={
        <>
          <Button variant="ghost" onClick={close}>
            닫기
          </Button>
          <Button type="submit" form="settings-form" variant="primary" loading={saving}>
            저장
          </Button>
        </>
      }
    >
      {me.isPending ? (
        <SkeletonRows rows={6} />
      ) : me.isError ? (
        <ErrorState onRetry={() => void me.refetch()} />
      ) : (
        <SettingsForm
          key={formKey}
          initialOrder={
            (me.data.settings?.kind_order?.length === 5
              ? me.data.settings.kind_order
              : KIND_ORDER_DEFAULT) as TaskKind[]
          }
          initialText={me.data.settings?.settings_text ?? ''}
          onSaved={() => {}}
        />
      )}
    </Drawer>
  );
}
