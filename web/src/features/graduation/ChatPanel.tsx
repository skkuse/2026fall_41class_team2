import { useQueryClient } from '@tanstack/react-query';
import { BookOpen, Brain, Flag, SendHorizontal, ShieldAlert } from 'lucide-react';
import { useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { toast } from 'sonner';
import { streamChat } from '@/api/chatStream';
import { errorMessage, isApiError } from '@/api/errors';
import {
  invalidateAfterChat,
  qk,
  useCreateReport,
  useHistory,
  useMe,
  useMyReports,
  useRoadmap,
} from '@/api/queries';
import type { Me } from '@/api/types';
import { Badge, CheckBadge } from '@/components/Badge';
import { Button } from '@/components/Button';
import { Modal } from '@/components/Dialog';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ExternalLink } from '@/components/ExternalLink';
import { SkeletonRows } from '@/components/Skeleton';
import { cn } from '@/lib/cn';
import { REPORT_KIND_LABEL, RESOLUTION_LABEL } from '@/lib/labels';
import { formatDate, formatSemester } from '@/lib/time';
import { chatReducer, historyToTurns, initialChatState, type AssistantTurn, type Turn } from './chatReducer';
import { ClaimBlock, DiagnosisBlock, InfeasibleBox, RoadmapBlock } from './ResultBlocks';

export const MAX_CHAT = 500;
export const DAILY_LIMIT = 20;
export const PRIVACY_NOTICE = '이름, 학번, 연락처 같은 개인정보는 입력하지 마세요';
export const LIMIT_REACHED = '오늘 질문을 모두 썼어요. 내일 다시 물어봐 주세요';
export const SUGGESTIONS = ['졸업까지 뭐가 남았어?', '2030년 1학기에 졸업하려면?', '다음 학기에 뭐 들어?'];
const MID_ERROR = '잠시 후 다시 시도해 주세요';

function preErrorText(code: string, message: string): string {
  if (code === 'chat_limit_exceeded') return LIMIT_REACHED;
  if (code === 'input_too_long') return message || `질문은 ${MAX_CHAT}자까지 쓸 수 있어요`;
  if (code === 'session_expired' || code === 'unauthorized')
    return '로그인이 만료되었어요. 다시 로그인해 주세요';
  if (code === 'network') return '서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요';
  return message || MID_ERROR;
}

/* ───────── 오류 신고 ───────── */

function ReportModal({ msgId, onClose }: { msgId: number | null; onClose: () => void }) {
  const create = useCreateReport();
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const close = () => {
    setText('');
    setError(null);
    onClose();
  };
  return (
    <Modal
      open={msgId !== null}
      onClose={close}
      title="오류 신고"
      footer={
        <>
          <Button variant="ghost" onClick={close}>
            취소
          </Button>
          <Button
            variant="primary"
            loading={create.isPending}
            disabled={!text.trim() || text.length > MAX_CHAT}
            onClick={() =>
              create.mutate(
                { msg_id: msgId, content: text.trim() },
                {
                  onSuccess: () => {
                    toast.success('신고했어요. 처리 결과는 ‘내 신고’에서 볼 수 있어요');
                    close();
                  },
                  onError: (e) => setError(errorMessage(e)),
                },
              )
            }
          >
            신고
          </Button>
        </>
      }
    >
      <label htmlFor="report-text" className="text-sub font-semibold">
        무엇이 틀렸나요?
      </label>
      <textarea
        id="report-text"
        rows={5}
        className="field mt-1"
        placeholder="예: SWE2001은 전공코어로 인정되는데 남은 학점에 반영되지 않았어요"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <p
        className={cn(
          'tabular mt-1 text-right text-cap',
          text.length > MAX_CHAT ? 'text-coral-ink' : 'text-ink',
        )}
      >
        {text.length}/{MAX_CHAT}
      </p>
      {error && (
        <p role="alert" className="text-sub text-coral-ink">
          {error}
        </p>
      )}
    </Modal>
  );
}

export function MyReportsModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const q = useMyReports(open);
  return (
    <Modal open={open} onClose={onClose} title="내 신고" className="max-w-lg">
      {q.isPending ? (
        <SkeletonRows rows={3} />
      ) : q.isError ? (
        <ErrorState onRetry={() => void q.refetch()} />
      ) : q.data.items.length === 0 ? (
        <EmptyState title="신고한 답이 없어요" description="답 아래 ‘오류 신고’로 틀린 답을 알려 주세요." />
      ) : (
        <ul className="flex flex-col gap-2">
          {q.data.items.map((r) => (
            <li key={r.report_id} className="rounded-card border border-line bg-cream/50 p-3">
              <div className="flex items-center gap-2">
                {r.status === 'open' ? (
                  <Badge tone="amber">처리 중</Badge>
                ) : (
                  <Badge tone="done">처리됨</Badge>
                )}
                <Badge tone="neutral">{REPORT_KIND_LABEL[r.kind]}</Badge>
                <span className="tabular ml-auto text-cap text-ink">{formatDate(r.created_at)}</span>
              </div>
              <p className="mt-2 text-sub">{r.content}</p>
              {r.status === 'resolved' && (
                <div className="mt-2 rounded-md bg-paper px-3 py-2 text-sub">
                  {r.resolution && (
                    <p>
                      <span className="font-semibold">원인:</span> {RESOLUTION_LABEL[r.resolution]}
                    </p>
                  )}
                  {r.admin_note && (
                    <p>
                      <span className="font-semibold">운영자 메모:</span> {r.admin_note}
                    </p>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

/* ───────── 답 풍선 ───────── */

function AssistantBubble({
  turn,
  me,
  busy,
  onQuickReply,
  onReport,
}: {
  turn: AssistantTurn;
  me: Me | undefined;
  busy: boolean;
  onQuickReply: (t: string) => void;
  onReport: (msgId: number) => void;
}) {
  const r = turn.result;
  const streaming = turn.phase === 'streaming';
  const showText = turn.text && !(turn.question && turn.text.trim() === turn.question.text.trim());
  return (
    <div className="flex flex-col items-start gap-1" data-testid="assistant-turn">
      <div className="flex w-full max-w-full flex-col gap-3 rounded-card border border-line bg-paper px-4 py-3 shadow-panel">
        {streaming && (
          <p className="flex items-center gap-2 text-sub text-ink" role="status" aria-live="polite">
            <span className="flex gap-0.5" aria-hidden>
              <span className="typing-dot size-1.5 rounded-full bg-green" />
              <span className="typing-dot size-1.5 rounded-full bg-green" />
              <span className="typing-dot size-1.5 rounded-full bg-green" />
            </span>
            {turn.status?.text ?? '답을 준비하는 중'}
          </p>
        )}
        {turn.question && (
          <div className="flex flex-col gap-2" aria-label="추가 질문">
            <p className="font-semibold text-green-dk">{turn.question.text}</p>
            {turn.question.missing.includes('transcript') && (
              <p className="text-sub text-ink">
                왼쪽 ‘이수 내역’ 표에 입력하고 저장한 뒤 다시 물어봐 주세요.
              </p>
            )}
            {(turn.question.options?.length ?? 0) > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {turn.question.options!.map((o) => (
                  <button
                    key={o}
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      onQuickReply(
                        turn.question!.missing.includes('target_semester') && /^\d{4}-[12]$/.test(o)
                          ? `목표 졸업 학기는 ${formatSemester(o)}야`
                          : o,
                      )
                    }
                    className="h-7 rounded-badge border border-green/40 bg-green-50 px-3 text-cap font-semibold text-green-dk hover:bg-green hover:text-on-green disabled:opacity-50"
                  >
                    {/^\d{4}-[12]$/.test(o) ? formatSemester(o) : o}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {r?.claim && <ClaimBlock claim={r.claim} />}
        {r?.diagnosis && <DiagnosisBlock d={r.diagnosis} />}
        {r?.roadmap && <RoadmapBlock roadmap={r.roadmap} />}
        {r?.infeasible && (
          <InfeasibleBox
            data={r.infeasible}
            target={me?.target_semester}
            onQuickReply={onQuickReply}
            disabled={busy}
          />
        )}
        {showText && <p className="whitespace-pre-wrap text-body text-green-dk">{turn.text}</p>}
        {turn.done?.text_source === 'code_text' && (
          <p className="text-cap text-ink">간단한 결과 글로 보여드렸어요</p>
        )}
        {turn.citations.length > 0 && (
          <div className="flex flex-col gap-1">
            <p className="text-cap font-semibold text-ink">근거 조항</p>
            <ul className="flex flex-wrap gap-1.5">
              {turn.citations.map((c) => (
                <li key={`${c.rule_id}-${c.article}`}>
                  <ExternalLink
                    href={c.source_url}
                    title={c.article}
                    className="inline-flex max-w-full items-center gap-1 rounded-badge border border-line bg-cream/60 px-2.5 py-1 text-cap text-green-dk hover:border-green hover:bg-green-50"
                  >
                    <BookOpen className="size-3 shrink-0" aria-hidden />
                    <span className="line-clamp-1">{c.article}</span>
                  </ExternalLink>
                </li>
              ))}
            </ul>
          </div>
        )}
        {turn.needsCheck.length > 0 && (
          <div className="rounded-card bg-amber-50 px-3 py-2 text-sub text-amber-ink">
            <p className="mb-1 flex items-center gap-1 font-semibold">
              <CheckBadge /> 직접 확인이 필요한 항목
            </p>
            <ul className="list-disc pl-5">
              {turn.needsCheck.map((n) => (
                <li key={n.target}>{n.reason}</li>
              ))}
            </ul>
          </div>
        )}
        {turn.memory.length > 0 && (
          <ul className="flex flex-wrap gap-1.5" aria-label="기억 제안">
            {turn.memory.map((m, i) => (
              <li
                key={i}
                className="inline-flex items-center gap-1 rounded-badge bg-green-50 px-2.5 py-1 text-cap text-green-dk"
              >
                <Brain className="size-3" aria-hidden />
                기억했어요: {m.content}
              </li>
            ))}
          </ul>
        )}
        {turn.error && (
          <div role="alert" className="rounded-card bg-coral-50 px-3 py-2 text-sub text-coral-ink">
            {turn.error.kind === 'pre'
              ? preErrorText(turn.error.code, turn.error.message)
              : turn.error.code === 'timeout'
                ? turn.error.message || '응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요'
                : MID_ERROR}
          </div>
        )}
      </div>
      {turn.phase !== 'streaming' && turn.msgId !== null && (
        <button
          type="button"
          onClick={() => onReport(turn.msgId!)}
          className="flex items-center gap-1 px-1 text-cap text-ink hover:text-coral-ink"
        >
          <Flag className="size-3" aria-hidden /> 오류 신고
        </button>
      )}
    </div>
  );
}

/* ───────── 채팅 칸 ───────── */

/** 오른쪽 "졸업요건 채팅" (README 3.6, 8.3, 12.4, 12.6). */
export function ChatPanel() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const history = useHistory();
  const saved = useRoadmap();
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const [input, setInput] = useState('');
  const [reportFor, setReportFor] = useState<number | null>(null);
  const [reportsOpen, setReportsOpen] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const seqRef = useRef(0);

  const historyTurns = useMemo(
    () => (history.data ? historyToTurns(history.data.items) : []),
    [history.data],
  );
  const turns: Turn[] = useMemo(() => [...historyTurns, ...state.turns], [historyTurns, state.turns]);
  const streaming = state.phase === 'streaming';
  const remaining = state.remaining ?? me?.chat_remaining_today ?? DAILY_LIMIT;
  const exhausted = remaining <= 0;
  const tooLong = input.length > MAX_CHAT;
  const savedRoadmapShown =
    saved.data &&
    !turns.some((t) => t.role === 'assistant' && t.result?.roadmap?.plan_id === saved.data?.plan_id);

  useEffect(() => () => abortRef.current?.abort(), []);
  // 새 말풍선과 흘러 들어오는 글을 따라 채팅 칸만 아래로 내린다(페이지는 그대로).
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [turns]);

  const send = (raw: string) => {
    const text = raw.trim();
    if (!text || streaming || exhausted || text.length > MAX_CHAT) return;
    seqRef.current += 1;
    dispatch({ type: 'send', text, id: `t${seqRef.current}` });
    setInput('');
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    streamChat(
      text,
      (event) => {
        dispatch({ type: 'event', event });
        if (event.event === 'done') {
          qc.setQueryData<Me>(qk.me, (m) =>
            m ? { ...m, chat_remaining_today: event.data.chat_remaining_today } : m,
          );
          void invalidateAfterChat(qc);
        }
      },
      { signal: ctrl.signal },
    ).catch((e: unknown) => {
      if (isApiError(e)) dispatch({ type: 'preError', code: e.code, message: e.message });
      else dispatch({ type: 'preError', code: 'internal', message: MID_ERROR });
    });
  };

  return (
    <section
      aria-label="졸업요건 채팅"
      className="flex h-full min-h-[640px] flex-col rounded-panel border border-line bg-paper shadow-panel"
    >
      <header className="flex items-center gap-3 px-5 pt-4 pb-3">
        <h2 className="text-title font-semibold">졸업요건 채팅</h2>
        <button
          type="button"
          onClick={() => setReportsOpen(true)}
          className="ml-auto text-sub font-semibold text-green hover:underline"
        >
          내 신고
        </button>
      </header>
      <div className="mx-5 flex items-center gap-2 rounded-card bg-amber-50 px-3 py-2 text-sub text-amber-ink">
        <ShieldAlert className="size-4 shrink-0" aria-hidden />
        <span className="flex-1">{PRIVACY_NOTICE}</span>
        <span className="tabular shrink-0 font-semibold" aria-label="오늘 남은 질문">
          오늘 남은 질문 {Math.max(0, remaining)}/{DAILY_LIMIT}
        </span>
      </div>

      <div ref={listRef} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-5 py-4">
        {history.isPending ? (
          <SkeletonRows rows={4} label="대화 불러오는 중" />
        ) : history.isError ? (
          <ErrorState message="지난 대화를 불러오지 못했어요" onRetry={() => void history.refetch()} />
        ) : null}
        {savedRoadmapShown && saved.data && (
          <details className="rounded-card border border-line bg-cream/40 p-3" open={turns.length === 0}>
            <summary className="cursor-pointer text-sub font-semibold">마지막으로 저장한 로드맵</summary>
            <div className="mt-2">
              <RoadmapBlock roadmap={saved.data} />
            </div>
          </details>
        )}
        {!history.isPending && turns.length === 0 && (
          <div className="flex flex-col items-center gap-3 py-6 text-center">
            <p className="text-sub text-ink">
              이수 내역을 저장한 뒤 물어보세요. 숫자는 규칙 엔진이 계산해요.
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  disabled={exhausted}
                  onClick={() => send(s)}
                  className="h-8 rounded-badge border border-line bg-cream px-3 text-sub font-semibold text-green-dk hover:border-green hover:bg-green-50 disabled:opacity-50"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((t) =>
          t.role === 'user' ? (
            <div key={t.id} className="flex justify-end">
              <p className="max-w-[85%] rounded-card bg-green-50 px-4 py-2.5 whitespace-pre-wrap text-green-dk">
                {t.text}
              </p>
            </div>
          ) : (
            <AssistantBubble
              key={t.id}
              turn={t}
              me={me}
              busy={streaming || exhausted}
              onQuickReply={send}
              onReport={setReportFor}
            />
          ),
        )}
      </div>

      <form
        className="border-t border-line p-4"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        {exhausted ? (
          <p role="status" className="rounded-card bg-cream px-4 py-3 text-center text-sub text-ink">
            {LIMIT_REACHED}
          </p>
        ) : (
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <textarea
                aria-label="질문 입력"
                rows={2}
                value={input}
                placeholder="예: 졸업까지 뭐가 남았어?"
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    send(input);
                  }
                }}
                aria-invalid={tooLong || undefined}
                className="field max-h-40 min-h-[44px]"
              />
              <p className={cn('tabular mt-1 text-right text-cap', tooLong ? 'text-coral-ink' : 'text-ink')}>
                {tooLong ? `${input.length - MAX_CHAT}자 넘음` : `${MAX_CHAT - input.length}자 남음`} · Enter
                전송, Shift+Enter 줄바꿈
              </p>
            </div>
            <Button
              type="submit"
              variant="primary"
              className="mb-6"
              disabled={!input.trim() || tooLong || streaming}
              loading={streaming}
              icon={<SendHorizontal className="size-4" />}
            >
              전송
            </Button>
          </div>
        )}
      </form>
      <ReportModal msgId={reportFor} onClose={() => setReportFor(null)} />
      <MyReportsModal open={reportsOpen} onClose={() => setReportsOpen(false)} />
    </section>
  );
}
