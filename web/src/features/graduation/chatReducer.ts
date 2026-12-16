/**
 * 졸업요건 채팅 화면 상태 (README 12.6).
 * idle → streaming(status, result?, tokens, citations, needsCheck, memory) → done | error
 */
import type {
  ChatEvent,
  Citation,
  DoneData,
  HistoryItem,
  MemoryUpdate,
  NeedsCheckItem,
  QuestionData,
  ResultData,
  StatusData,
} from '@/api/types';

export type UserTurn = { id: string; role: 'user'; text: string; msgId?: number | null };

export type AssistantTurn = {
  id: string;
  role: 'assistant';
  phase: 'streaming' | 'done' | 'error';
  status: StatusData | null;
  question: QuestionData | null;
  result: ResultData | null;
  text: string;
  sawToken: boolean;
  citations: Citation[];
  needsCheck: NeedsCheckItem[];
  memory: MemoryUpdate[];
  done: DoneData | null;
  /** pre: 스트림을 열기 전 JSON 오류, mid: 스트림 중 `error` 이벤트 */
  error: { kind: 'pre' | 'mid'; code: string; message: string } | null;
  msgId: number | null;
  fromHistory?: boolean;
};

export type Turn = UserTurn | AssistantTurn;

export type ChatState = {
  phase: 'idle' | 'streaming' | 'done' | 'error';
  turns: Turn[];
  remaining: number | null;
};

export type ChatAction =
  | { type: 'send'; text: string; id: string }
  | { type: 'event'; event: ChatEvent }
  | { type: 'preError'; code: string; message: string }
  | { type: 'history'; items: HistoryItem[] }
  | { type: 'reset' };

export const initialChatState: ChatState = { phase: 'idle', turns: [], remaining: null };

export function emptyAssistant(id: string): AssistantTurn {
  return {
    id,
    role: 'assistant',
    phase: 'streaming',
    status: null,
    question: null,
    result: null,
    text: '',
    sawToken: false,
    citations: [],
    needsCheck: [],
    memory: [],
    done: null,
    error: null,
    msgId: null,
  };
}

function updateLast(state: ChatState, fn: (t: AssistantTurn) => AssistantTurn): Turn[] {
  const turns = state.turns.slice();
  for (let i = turns.length - 1; i >= 0; i--) {
    const t = turns[i];
    if (t.role === 'assistant') {
      turns[i] = fn(t);
      break;
    }
  }
  return turns;
}

function mergeCitations(a: Citation[], b: Citation[]): Citation[] {
  const seen = new Set(a.map((c) => `${c.rule_id}|${c.article}`));
  return [...a, ...b.filter((c) => !seen.has(`${c.rule_id}|${c.article}`))];
}

export function applyEvent(turn: AssistantTurn, ev: ChatEvent): AssistantTurn {
  switch (ev.event) {
    case 'status': {
      // 토큰을 받은 뒤 writing 상태가 다시 오면 서버가 LLM 글을 code_text로 바꾸는 것이므로 글을 비운다.
      const reset = ev.data.stage === 'writing' && turn.sawToken;
      return { ...turn, status: ev.data, ...(reset ? { text: '', sawToken: false } : {}) };
    }
    case 'question':
      return { ...turn, question: ev.data };
    case 'result': {
      // 서버는 빈 칸을 null로 보낸다: 앞서 받은 결과를 null로 덮지 않는다.
      const incoming = Object.fromEntries(Object.entries(ev.data).filter(([, v]) => v != null));
      return { ...turn, result: { ...(turn.result ?? {}), ...incoming } as ResultData };
    }
    case 'citation':
      return { ...turn, citations: mergeCitations(turn.citations, ev.data.items) };
    case 'needs_check':
      return { ...turn, needsCheck: ev.data.items };
    case 'token':
      return { ...turn, text: turn.text + ev.data.text, sawToken: true };
    case 'memory':
      return { ...turn, memory: [...turn.memory, ...ev.data.proposals] };
    case 'done':
      return { ...turn, phase: 'done', done: ev.data, msgId: ev.data.msg_id, status: null };
    case 'error':
      return {
        ...turn,
        phase: 'error',
        status: null,
        error: { kind: 'mid', code: ev.data.code, message: ev.data.message },
      };
    default:
      return turn;
  }
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'send':
      return {
        ...state,
        phase: 'streaming',
        turns: [
          ...state.turns,
          { id: `${action.id}-u`, role: 'user', text: action.text },
          emptyAssistant(`${action.id}-a`),
        ],
      };
    case 'event': {
      const ev = action.event;
      const turns = updateLast(state, (t) => applyEvent(t, ev));
      if (ev.event === 'done')
        return { ...state, turns, phase: 'done', remaining: ev.data.chat_remaining_today };
      if (ev.event === 'error') return { ...state, turns, phase: 'error' };
      return { ...state, turns };
    }
    case 'preError': {
      const turns = updateLast(state, (t) => ({
        ...t,
        phase: 'error',
        status: null,
        error: { kind: 'pre', code: action.code, message: action.message },
      }));
      return {
        ...state,
        turns,
        phase: 'error',
        remaining: action.code === 'chat_limit_exceeded' ? 0 : state.remaining,
      };
    }
    case 'history':
      return { ...state, turns: [...historyToTurns(action.items), ...state.turns] };
    case 'reset':
      return initialChatState;
    default:
      return state;
  }
}

type Payload = Record<string, unknown> | null;

function pickArray<T>(v: unknown): T[] {
  if (Array.isArray(v)) return v as T[];
  if (v && typeof v === 'object' && Array.isArray((v as { items?: unknown }).items))
    return (v as { items: T[] }).items;
  return [];
}

/** `GET /graduation/history`의 답 `payload`(result·citation·needs_check)를 풍선으로 되살린다. */
export function historyToTurns(items: HistoryItem[]): Turn[] {
  const sorted = [...items].sort((a, b) => a.created_at.localeCompare(b.created_at) || a.msg_id - b.msg_id);
  return sorted.map((h): Turn => {
    if (h.role === 'user') return { id: `h${h.msg_id}`, role: 'user', text: h.content, msgId: h.msg_id };
    const p = (h.payload ?? null) as Payload;
    const result = (p?.result ??
      (p && ('diagnosis' in p || 'roadmap' in p || 'claim' in p || 'infeasible' in p)
        ? p
        : null)) as ResultData | null;
    const question = (p?.question ?? null) as QuestionData | null;
    return {
      ...emptyAssistant(`h${h.msg_id}`),
      phase: 'done',
      fromHistory: true,
      msgId: h.msg_id,
      text: h.content,
      result: result && Object.keys(result).length ? result : null,
      question,
      citations: pickArray<Citation>(p?.citation ?? p?.citations),
      needsCheck: pickArray<NeedsCheckItem>(p?.needs_check),
      memory: pickArray<MemoryUpdate>(
        (p?.memory as { proposals?: unknown } | undefined)?.proposals ?? p?.memory,
      ),
      done:
        p?.text_source === 'code_text'
          ? { msg_id: h.msg_id, chat_remaining_today: 0, text_source: 'code_text' }
          : null,
    };
  });
}
