import type { components } from '@/api/schema';

type S = components['schemas'];

export const KIND_LABEL: Record<S['TaskOut']['kind'], string> = {
  lecture: '강의',
  quiz: '퀴즈',
  assignment: '과제',
  exam: '시험',
  other: '기타',
};

export const KIND_ORDER_DEFAULT: S['TaskOut']['kind'][] = ['lecture', 'quiz', 'assignment', 'exam', 'other'];

export const DEFAULT_MINUTES: Record<S['TaskOut']['kind'], number> = {
  lecture: 60,
  quiz: 30,
  assignment: 120,
  exam: 120,
  other: 30,
};

export const TASK_SOURCE_LABEL: Record<S['TaskOut']['source'], string> = {
  ics: 'i-Campus',
  academic: '학사',
  notice: '공지',
  manual: '직접',
  posting: '공고',
};

export const CARD_KIND_LABEL: Record<S['CardOut']['kind'], string> = {
  event: '행사',
  lecture: '특강',
  club: '동아리',
};

export const NOTICE_CATEGORIES: { id: S['NoticeOut']['category']; label: string }[] = [
  { id: 'school', label: '학교 전체' },
  { id: 'department', label: '학과' },
  { id: 'scholarship', label: '장학' },
  { id: 'club', label: '동아리 모집' },
  { id: 'freshman', label: '신입생 필수' },
];

export const NOTICE_CATEGORY_LABEL = Object.fromEntries(
  NOTICE_CATEGORIES.map((c) => [c.id, c.label]),
) as Record<S['NoticeOut']['category'], string>;

export const POSTING_CATEGORIES: { id: S['PostingOut']['category']; label: string }[] = [
  { id: 'undergrad_researcher', label: '학부연구생' },
  { id: 'research_assistant', label: '연구조교' },
  { id: 'intern', label: '인턴' },
  { id: 'ta', label: 'TA' },
  { id: 'short_project', label: '단기 연구 프로젝트' },
];

export const POSTING_CATEGORY_LABEL = Object.fromEntries(
  POSTING_CATEGORIES.map((c) => [c.id, c.label]),
) as Record<S['PostingOut']['category'], string>;

export const POSTING_STATUS_LABEL: Record<S['PostingOut']['status'], string> = {
  open: '게시 중',
  closed: '마감',
  removed: '내림',
};

export const MEMORY_CATEGORIES: { id: S['MemoryItem']['category']; label: string; description: string }[] = [
  { id: 'interest', label: '관심 분야', description: '가입할 때 고른 관심 분야예요.' },
  { id: 'preference', label: '성향·가중치', description: '설정에 적은 글에서 나온 추천 선호예요.' },
  { id: 'reaction', label: '반응 기록', description: '추천 카드에 남긴 반응을 요약했어요.' },
  { id: 'fact', label: '대화 사실', description: '졸업요건 대화에서 나온 사실이에요.' },
  { id: 'academic', label: '학번·이수 정보', description: '진단과 로드맵에 쓰는 정보예요.' },
];

export const MEMORY_SOURCE_LABEL: Record<S['MemoryItem']['source'], string> = {
  signup: '가입 질문',
  setting: '설정',
  reaction: '카드 반응',
  chat: '졸업요건 대화',
  user_edit: '직접 수정',
};

export const MEMORY_KEY_LABEL: Record<string, string> = {
  student_no: '학번',
  admission_year: '입학년도',
  target_semester: '목표 졸업 학기',
  credits_per_semester: '학기당 학점',
  interests: '관심 분야',
  kind_order: '오늘의 플랜 순서',
};

export const RESOLUTION_LABEL: Record<NonNullable<S['ReportOut']['resolution']>, string> = {
  student_misunderstanding: '학생 오해',
  rule_data_error: '규칙 데이터 오류',
  rule_changed: '학교 규정 변경',
  department_exception: '학과 개별 승인',
};

export const REPORT_KIND_LABEL: Record<S['ReportOut']['kind'], string> = {
  student: '학생 신고',
  auto: '자동 신고',
  task: '확인 작업',
};

export const LATENCY_GROUP_LABEL: Record<string, string> = {
  home: '홈',
  save: '저장 요청',
  chat_first: '채팅 첫 이벤트',
  chat_total: '채팅 전체',
  plan_reset: '플랜 재설정',
  roadmap_verify: '로드맵 검증',
};

export const VIOLATION_LABEL: Record<string, string> = {
  credit_cap: '학기 학점 상한',
  prerequisite: '선수과목',
  requirement_unmet: '요건 미충족',
  duplicate: '중복 과목',
  unknown_course: '교육과정에 없는 과목',
  not_offered: '개설되지 않는 학기',
};
