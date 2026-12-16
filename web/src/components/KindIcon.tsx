import { Circle, FileText, ListChecks, PenLine, PlayCircle, type LucideIcon } from 'lucide-react';
import type { TaskKind } from '@/api/types';
import { KIND_LABEL } from '@/lib/labels';
import { cn } from '@/lib/cn';

const ICON: Record<TaskKind, LucideIcon> = {
  lecture: PlayCircle,
  quiz: ListChecks,
  assignment: FileText,
  exam: PenLine,
  other: Circle,
};

export function KindIcon({ kind, className }: { kind: TaskKind; className?: string }) {
  const Icon = ICON[kind];
  return (
    <Icon aria-label={KIND_LABEL[kind]} role="img" className={cn('size-4 shrink-0 text-green', className)} />
  );
}
