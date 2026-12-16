/** TanStack Query 키와 훅 (README 12.5). */
import {
  keepPreviousData,
  queryOptions,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from '@tanstack/react-query';
import { toast } from 'sonner';
import { api, unwrap } from './client';
import { errorMessage } from './errors';
import type {
  AdminNoticeList,
  Card,
  HomeResponse,
  Me,
  MemoryResponse,
  NoticeCategory,
  PostingCategory,
  Reaction,
  Resolution,
  TaskCreate,
  TaskKind,
  TranscriptRecordIn,
} from './types';
import type { components } from './schema';

type S = components['schemas'];

export const qk = {
  me: ['me'] as const,
  interests: ['interests'] as const,
  home: ['home'] as const,
  tasks: ['tasks'] as const,
  candidates: ['candidates'] as const,
  notices: (category: string, q: string) => ['notices', category, q] as const,
  mustKnow: ['must-know'] as const,
  recommendations: ['recommendations'] as const,
  saved: ['saved'] as const,
  postings: (category: string) => ['postings', category] as const,
  links: ['links'] as const,
  gradMeta: ['graduation-meta'] as const,
  transcript: ['transcript'] as const,
  history: ['graduation-history'] as const,
  roadmap: ['roadmap'] as const,
  reportsMine: ['reports-mine'] as const,
  memory: ['memory'] as const,
  admin: {
    reports: (status: string, kind: string) => ['admin', 'reports', status, kind] as const,
    notices: (q: string) => ['admin', 'notices', q] as const,
    postings: ['admin', 'postings'] as const,
    links: ['admin', 'links'] as const,
    metrics: (weeks: number) => ['admin', 'metrics', weeks] as const,
  },
};

const MIN = 60_000;

export const SAVE_FAILED = '저장하지 못했어요. 다시 시도해 주세요';

function invalidate(qc: QueryClient, keys: QueryKey[]) {
  return Promise.all(keys.map((queryKey) => qc.invalidateQueries({ queryKey })));
}

function failToast(e: unknown) {
  const msg = errorMessage(e);
  toast.error(msg && msg !== '잠시 후 다시 시도해 주세요' ? msg : SAVE_FAILED);
}

/* ───────────── 계정·메타 ───────────── */

export function useMe(enabled = true) {
  return useQuery({
    queryKey: qk.me,
    queryFn: () => unwrap(api.GET('/api/v1/me')),
    enabled,
    staleTime: 30_000,
  });
}

export function useInterests() {
  return useQuery({
    queryKey: qk.interests,
    queryFn: () => unwrap(api.GET('/api/v1/meta/interests')),
    staleTime: 60 * MIN,
  });
}

export function useOnboarding() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: S['OnboardingRequest']) => unwrap(api.POST('/api/v1/me/onboarding', { body })),
    onSuccess: () => invalidate(qc, [qk.me]),
  });
}

export function useSaveSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: ['settings'],
    mutationFn: (body: S['SettingsRequest']) => unwrap(api.PUT('/api/v1/me/settings', { body })),
    onSuccess: () => invalidate(qc, [qk.me, qk.home, qk.memory]),
  });
}

export function useConnectIcs() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => unwrap(api.PUT('/api/v1/me/ics-link', { body: { url } })),
    onSuccess: () => invalidate(qc, [qk.me, qk.home]),
  });
}

export function useDisconnectIcs() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/v1/me/ics-link')),
    onSuccess: () => invalidate(qc, [qk.me, qk.home]),
    onError: failToast,
  });
}

export function useDeleteAccount() {
  return useMutation({ mutationFn: () => unwrap(api.DELETE('/api/v1/me')) });
}

/* ───────────── 홈·할 일·플랜 ───────────── */

/** 홈 쿼리 설정. useHome과 RequireAuth의 미리 불러오기가 같은 키·함수를 쓴다. */
export const homeQuery = queryOptions({
  queryKey: qk.home,
  queryFn: () => unwrap(api.GET('/api/v1/home')),
  staleTime: 30_000,
});

export function useHome(
  opts: {
    refetchInterval?:
      number | false | ((q: { state: { data?: HomeResponse; dataUpdateCount: number } }) => number | false);
  } = {},
) {
  return useQuery({ ...homeQuery, refetchInterval: opts.refetchInterval });
}

export function useTodoTasks(enabled: boolean) {
  return useQuery({
    queryKey: [...qk.tasks, 'todo'],
    queryFn: () => unwrap(api.GET('/api/v1/tasks', { params: { query: { status: 'todo' } } })),
    enabled,
  });
}

const TASK_KEYS: QueryKey[] = [qk.home, qk.tasks, qk.candidates];

/** 할 일 체크: 즉시 줄 긋고(낙관적) PATCH, 실패하면 되돌리고 토스트 (README 12.4). */
export function useToggleTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, done }: { taskId: number; done: boolean }) =>
      unwrap(
        api.PATCH('/api/v1/tasks/{task_id}', {
          params: { path: { task_id: taskId } },
          body: { status: done ? 'done' : 'todo' },
        }),
      ),
    onMutate: async ({ taskId, done }) => {
      await qc.cancelQueries({ queryKey: qk.home });
      const prev = qc.getQueryData<HomeResponse>(qk.home);
      if (prev) {
        qc.setQueryData<HomeResponse>(qk.home, {
          ...prev,
          tasks: {
            ...prev.tasks,
            items: (prev.tasks.items ?? []).map((t) =>
              t.task_id === taskId
                ? {
                    ...t,
                    status: done ? 'done' : 'todo',
                    done_at: done ? new Date().toISOString() : null,
                    display_state: done ? 'done' : t.display_state === 'done' ? 'todo' : t.display_state,
                  }
                : t,
            ),
          },
        });
      }
      return { prev };
    },
    onError: (e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(qk.home, ctx.prev);
      failToast(e);
    },
    onSettled: () => invalidate(qc, TASK_KEYS),
  });
}

export function usePatchTaskMinutes() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, minutes }: { taskId: number; minutes: number }) =>
      unwrap(
        api.PATCH('/api/v1/tasks/{task_id}', {
          params: { path: { task_id: taskId } },
          body: { estimated_minutes: minutes },
        }),
      ),
    onError: failToast,
    onSettled: () => invalidate(qc, TASK_KEYS),
  });
}

export function useCreateTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: TaskCreate) => unwrap(api.POST('/api/v1/tasks', { body })),
    onSuccess: () => invalidate(qc, TASK_KEYS),
  });
}

export function useDeleteTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (taskId: number) =>
      unwrap(api.DELETE('/api/v1/tasks/{task_id}', { params: { path: { task_id: taskId } } })),
    onError: failToast,
    onSettled: () => invalidate(qc, TASK_KEYS),
  });
}

export function useCandidates(enabled: boolean) {
  return useQuery({
    queryKey: qk.candidates,
    queryFn: () => unwrap(api.GET('/api/v1/tasks/candidates')),
    enabled,
  });
}

export function useAcceptCandidate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (noticeId: number) =>
      unwrap(
        api.POST('/api/v1/tasks/candidates/{notice_id}/accept', {
          params: { path: { notice_id: noticeId } },
        }),
      ),
    onError: failToast,
    onSettled: () => invalidate(qc, TASK_KEYS),
  });
}

export function useDismissCandidate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (noticeId: number) =>
      unwrap(
        api.POST('/api/v1/tasks/candidates/{notice_id}/dismiss', {
          params: { path: { notice_id: noticeId } },
        }),
      ),
    onError: failToast,
    onSettled: () => invalidate(qc, [qk.candidates, qk.home]),
  });
}

export function usePlanReset() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/plan/reset')),
    onSuccess: (res) => {
      const prev = qc.getQueryData<HomeResponse>(qk.home);
      if (prev) qc.setQueryData<HomeResponse>(qk.home, { ...prev, plan: { status: 'ok', ...res.plan } });
    },
    onError: failToast,
  });
}

/* ───────────── 소식·추천·공고·링크 ───────────── */

export function useNotices(category: NoticeCategory, q: string) {
  return useInfiniteQuery({
    queryKey: qk.notices(category, q),
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET('/api/v1/notices', {
          params: { query: { category, q: q || undefined, cursor: pageParam ?? undefined } },
        }),
      ),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 5 * MIN,
    placeholderData: keepPreviousData,
  });
}

export function useRecommendations(saved: boolean) {
  return useQuery({
    queryKey: saved ? qk.saved : qk.recommendations,
    queryFn: () =>
      unwrap(api.GET('/api/v1/recommendations', { params: { query: saved ? { saved: true } : {} } })),
  });
}

type CardsCtx = {
  home?: HomeResponse;
  saved?: S['RecommendationsResponse'];
  recs?: S['RecommendationsResponse'];
};

/** 카드 반응: 저장·관심 없음은 낙관적 갱신, 실패하면 되돌림 (README 3.5-6, 12.5). */
export function useReactCard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ recId, reaction }: { recId: number; reaction: Reaction }) =>
      unwrap(
        api.POST('/api/v1/recommendations/{rec_id}/reaction', {
          params: { path: { rec_id: recId } },
          body: { reaction },
        }),
      ),
    onMutate: async ({ recId, reaction }): Promise<CardsCtx> => {
      await Promise.all(
        [qk.home, qk.saved, qk.recommendations].map((queryKey) => qc.cancelQueries({ queryKey })),
      );
      const ctx: CardsCtx = {
        home: qc.getQueryData(qk.home),
        saved: qc.getQueryData(qk.saved),
        recs: qc.getQueryData(qk.recommendations),
      };
      const apply = (items: Card[] | undefined) =>
        (items ?? [])
          .filter((c) => !(c.rec_id === recId && reaction === 'not_interested'))
          .map((c) => (c.rec_id === recId ? { ...c, reaction } : c));
      if (ctx.home)
        qc.setQueryData<HomeResponse>(qk.home, {
          ...ctx.home,
          cards: { ...ctx.home.cards, items: apply(ctx.home.cards.items) },
        });
      if (ctx.recs) qc.setQueryData(qk.recommendations, { ...ctx.recs, items: apply(ctx.recs.items) });
      if (ctx.saved)
        qc.setQueryData(qk.saved, {
          ...ctx.saved,
          items: apply(ctx.saved.items).filter((c) => c.reaction === 'saved'),
        });
      return ctx;
    },
    onError: (e, _v, ctx) => {
      if (ctx?.home) qc.setQueryData(qk.home, ctx.home);
      if (ctx?.saved) qc.setQueryData(qk.saved, ctx.saved);
      if (ctx?.recs) qc.setQueryData(qk.recommendations, ctx.recs);
      failToast(e);
    },
    onSettled: () => invalidate(qc, [qk.home, qk.recommendations, qk.saved]),
  });
}

export function usePostings(category: PostingCategory | 'all') {
  return useQuery({
    queryKey: qk.postings(category),
    queryFn: () =>
      unwrap(api.GET('/api/v1/postings', { params: { query: category === 'all' ? {} : { category } } })),
  });
}

export function usePostingToTasks() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (postingId: number) =>
      unwrap(
        api.POST('/api/v1/postings/{posting_id}/to-tasks', { params: { path: { posting_id: postingId } } }),
      ),
    onSuccess: () => invalidate(qc, [qk.home, qk.tasks]),
  });
}

export function useLinks() {
  return useQuery({
    queryKey: qk.links,
    queryFn: () => unwrap(api.GET('/api/v1/links')),
    staleTime: 60 * MIN,
  });
}

/* ───────────── 졸업요건 ───────────── */

export function useGradMeta() {
  return useQuery({
    queryKey: qk.gradMeta,
    queryFn: () => unwrap(api.GET('/api/v1/graduation/meta')),
    staleTime: 60 * MIN,
  });
}

export function useTranscript() {
  return useQuery({ queryKey: qk.transcript, queryFn: () => unwrap(api.GET('/api/v1/transcript')) });
}

export function useSaveTranscript() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { records: TranscriptRecordIn[]; evaluations: Record<string, { done: boolean }> }) =>
      unwrap(api.PUT('/api/v1/transcript', { body })),
    onSuccess: (data) => {
      // 저장하면 표가 새 값으로 다시 그려지므로(편집기 다시 만들기) 알림은 여기서 띄운다.
      toast.success('이수 내역을 저장했어요');
      qc.setQueryData(qk.transcript, data);
      return invalidate(qc, [qk.transcript, qk.gradMeta]);
    },
  });
}

export function useHistory() {
  return useQuery({
    queryKey: qk.history,
    queryFn: () => unwrap(api.GET('/api/v1/graduation/history', { params: { query: { limit: 30 } } })),
    // 채팅 중에는 다시 불러오지 않는다(화면 상태와 겹치지 않게). 화면을 다시 열면 새로 읽는다.
    staleTime: 0,
    refetchOnMount: 'always',
  });
}

export function useRoadmap() {
  return useQuery({ queryKey: qk.roadmap, queryFn: () => unwrap(api.GET('/api/v1/roadmap')) });
}

export function useVerifyRoadmap() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: S['RoadmapVerifyRequest']) => unwrap(api.POST('/api/v1/roadmap/verify', { body })),
    onSuccess: () => invalidate(qc, [qk.roadmap]),
  });
}

export function useCreateReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: S['ReportCreate']) => unwrap(api.POST('/api/v1/reports', { body })),
    onSuccess: () => invalidate(qc, [qk.reportsMine]),
  });
}

export function useMyReports(enabled = true) {
  return useQuery({
    queryKey: qk.reportsMine,
    queryFn: () => unwrap(api.GET('/api/v1/reports/mine')),
    enabled,
  });
}

/** 채팅 `done` 뒤에 다시 불러오는 쿼리 (README 12.5). */
export function invalidateAfterChat(qc: QueryClient) {
  return invalidate(qc, [qk.me, qk.roadmap, qk.transcript, qk.memory, qk.reportsMine]);
}

/* ───────────── 내 기억 ───────────── */

export function useMemory() {
  return useQuery({ queryKey: qk.memory, queryFn: () => unwrap(api.GET('/api/v1/memory')) });
}

export function usePatchMemory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: S['MemoryPatch'] }) =>
      unwrap(api.PATCH('/api/v1/memory/{memory_id}', { params: { path: { memory_id: id } }, body })),
    onSuccess: () => invalidate(qc, [qk.memory, qk.me]),
  });
}

export function useDeleteMemory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      unwrap(api.DELETE('/api/v1/memory/{memory_id}', { params: { path: { memory_id: id } } })),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: qk.memory });
      const prev = qc.getQueryData<MemoryResponse>(qk.memory);
      if (prev)
        qc.setQueryData<MemoryResponse>(qk.memory, {
          ...prev,
          items: prev.items.filter((m) => m.memory_id !== id),
        });
      return { prev };
    },
    onError: (e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(qk.memory, ctx.prev);
      failToast(e);
    },
    onSettled: () => invalidate(qc, [qk.memory, qk.me]),
  });
}

/* ───────────── 관리자 ───────────── */

export function useAdminReports(
  status: 'open' | 'resolved' | 'all',
  kind: 'all' | 'student' | 'auto' | 'task',
) {
  return useQuery({
    queryKey: qk.admin.reports(status, kind),
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/admin/reports', {
          params: {
            query: {
              status: status === 'all' ? undefined : status,
              kind: kind === 'all' ? undefined : kind,
            },
          },
        }),
      ),
  });
}

export function useResolveReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, resolution, note }: { id: number; resolution: Resolution; note: string }) =>
      unwrap(
        api.PATCH('/api/v1/admin/reports/{report_id}', {
          params: { path: { report_id: id } },
          body: { resolution, admin_note: note || null },
        }),
      ),
    onSuccess: () => invalidate(qc, [['admin', 'reports']]),
  });
}

export function useAdminNotices(q: string) {
  return useQuery<AdminNoticeList>({
    queryKey: qk.admin.notices(q),
    queryFn: () => unwrap(api.GET('/api/v1/admin/notices', { params: { query: { q: q || undefined } } })),
    placeholderData: keepPreviousData,
  });
}

export function usePutMustKnow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, from, to }: { id: number; from: string; to: string }) =>
      unwrap(
        api.PUT('/api/v1/admin/must-know/{notice_id}', {
          params: { path: { notice_id: id } },
          body: { must_from: from, must_to: to },
        }),
      ),
    onSuccess: () => invalidate(qc, [['admin', 'notices'], qk.mustKnow, qk.home]),
  });
}

export function useDeleteMustKnow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      unwrap(api.DELETE('/api/v1/admin/must-know/{notice_id}', { params: { path: { notice_id: id } } })),
    onError: failToast,
    onSuccess: () => invalidate(qc, [['admin', 'notices'], qk.mustKnow, qk.home]),
  });
}

export function useAdminPostings() {
  return useQuery({ queryKey: qk.admin.postings, queryFn: () => unwrap(api.GET('/api/v1/admin/postings')) });
}

export function usePatchPosting() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: S['AdminPostingPatch'] }) =>
      unwrap(
        api.PATCH('/api/v1/admin/postings/{posting_id}', { params: { path: { posting_id: id } }, body }),
      ),
    onSuccess: () => invalidate(qc, [qk.admin.postings, ['postings']]),
  });
}

export function useAdminLinks() {
  return useQuery({ queryKey: qk.admin.links, queryFn: () => unwrap(api.GET('/api/v1/admin/links')) });
}

export function useCreateLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: S['LinkCreate']) => unwrap(api.POST('/api/v1/admin/links', { body })),
    onSuccess: () => invalidate(qc, [qk.admin.links, qk.links]),
  });
}

export function usePatchLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: S['LinkPatch'] }) =>
      unwrap(api.PATCH('/api/v1/admin/links/{link_id}', { params: { path: { link_id: id } }, body })),
    onSuccess: () => invalidate(qc, [qk.admin.links, qk.links]),
  });
}

export function useDeleteLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      unwrap(api.DELETE('/api/v1/admin/links/{link_id}', { params: { path: { link_id: id } } })),
    onError: failToast,
    onSettled: () => invalidate(qc, [qk.admin.links, qk.links]),
  });
}

export function useAdminMetrics(weeks = 12) {
  return useQuery({
    queryKey: qk.admin.metrics(weeks),
    queryFn: () => unwrap(api.GET('/api/v1/admin/metrics', { params: { query: { weeks } } })),
  });
}

export function useMetricSample() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: S['MetricSampleIn']) => unwrap(api.POST('/api/v1/admin/metrics/samples', { body })),
    onSuccess: () => invalidate(qc, [['admin', 'metrics']]),
  });
}

export function useMetricNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: S['MetricNoteIn']) => unwrap(api.POST('/api/v1/admin/metrics/notes', { body })),
    onSuccess: () => invalidate(qc, [['admin', 'metrics']]),
  });
}

export type { Me, TaskKind };
