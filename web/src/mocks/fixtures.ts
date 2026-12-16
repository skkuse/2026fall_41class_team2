/** MSW 가짜 데이터. 시각은 "지금" 기준 상대값으로 만들어 임박·지연이 늘 보이게 한다. */
import type { components } from '@/api/schema';

type S = components['schemas'];

const H = 3600_000;
const D = 24 * H;
const iso = (t: number) => new Date(t).toISOString();

export const INTERESTS = [
  'AI·머신러닝',
  '데이터·클라우드',
  '웹·앱 개발',
  '보안',
  '게임·그래픽스',
  '임베디드·IoT·로보틱스',
  '알고리즘·대회',
  '창업',
  '연구·대학원',
  '취업·커리어',
  '공모전·해커톤',
  '봉사·교류',
];

type TaskSeed = Omit<S['TaskOut'], 'display_state'>;

export function seedTasks(now: number): TaskSeed[] {
  return [
    {
      task_id: 101,
      source: 'ics',
      title: '6주차 강의: 요구사항 명세',
      kind: 'lecture',
      due_at: iso(now + 5 * H),
      status: 'todo',
      done_at: null,
      estimated_minutes: 60,
      course_name: '소프트웨어공학개론',
      url: 'https://canvas.skku.edu/courses/1001',
      deletable: false,
    },
    {
      task_id: 102,
      source: 'ics',
      title: '퀴즈 2: 연결 리스트',
      kind: 'quiz',
      due_at: iso(now + 8 * H),
      status: 'todo',
      done_at: null,
      estimated_minutes: 30,
      course_name: '자료구조개론',
      url: 'https://canvas.skku.edu/courses/1002',
      deletable: false,
    },
    {
      task_id: 103,
      source: 'ics',
      title: '과제 1: 프로세스 스케줄러',
      kind: 'assignment',
      due_at: iso(now - 30 * H),
      status: 'todo',
      done_at: null,
      estimated_minutes: 120,
      course_name: '운영체제',
      url: 'https://canvas.skku.edu/courses/1003',
      deletable: false,
    },
    {
      task_id: 104,
      source: 'ics',
      title: '팀 프로젝트 요구사항 명세서 제출',
      kind: 'assignment',
      due_at: iso(now + 50 * H),
      status: 'todo',
      done_at: null,
      estimated_minutes: 180,
      course_name: '소프트웨어공학개론',
      url: 'https://canvas.skku.edu/courses/1001',
      deletable: false,
    },
    {
      task_id: 105,
      source: 'ics',
      title: '중간고사',
      kind: 'exam',
      due_at: iso(now + 6 * D),
      status: 'todo',
      done_at: null,
      estimated_minutes: 120,
      course_name: '확률및통계',
      url: null,
      deletable: false,
    },
    {
      task_id: 106,
      source: 'academic',
      title: '2027-1 수강신청 장바구니 확인',
      kind: 'other',
      due_at: iso(now + 3 * D),
      status: 'todo',
      done_at: null,
      estimated_minutes: 30,
      course_name: null,
      url: 'https://www.skku.edu/skku/edu/bachelor/ca_de_schedule01.do',
      deletable: false,
    },
    {
      task_id: 107,
      source: 'manual',
      title: '알고리즘 스터디 문제 3개 풀기',
      kind: 'other',
      due_at: iso(now + 2 * D),
      status: 'todo',
      done_at: null,
      estimated_minutes: 90,
      course_name: null,
      url: null,
      deletable: true,
    },
    {
      task_id: 108,
      source: 'ics',
      title: '5주차 강의: 객체지향 분석',
      kind: 'lecture',
      due_at: iso(now + 20 * H),
      status: 'done',
      done_at: iso(now - 2 * H),
      estimated_minutes: 60,
      course_name: '소프트웨어공학개론',
      url: null,
      deletable: false,
    },
    {
      task_id: 109,
      source: 'notice',
      title: '2026학년도 2학기 국가장학금 2차 신청',
      kind: 'other',
      due_at: iso(now + 12 * D),
      status: 'todo',
      done_at: null,
      estimated_minutes: 30,
      course_name: null,
      url: 'https://www.skku.edu/skku/campus/skk_comm/notice01.do',
      deletable: true,
    },
    {
      task_id: 110,
      source: 'academic',
      title: '신입생 필수: 성균인성교육 온라인 수강',
      kind: 'lecture',
      due_at: iso(now + 9 * D),
      status: 'todo',
      done_at: null,
      estimated_minutes: 60,
      course_name: null,
      url: null,
      deletable: false,
    },
  ];
}

export function seedCandidates(now: number): (S['CandidateOut'] & { posted_at: string })[] {
  return [
    {
      notice_id: 201,
      title: '2026 SW중심대학 해커톤 참가 신청',
      deadline: iso(now + 5 * D),
      url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=201',
      posted_at: iso(now - 2 * D),
    },
    {
      notice_id: 202,
      title: '소프트웨어학과 학생회 간식 행사 사전 신청',
      deadline: iso(now + 2 * D),
      url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=202',
      posted_at: iso(now - 1 * D),
    },
    {
      notice_id: 203,
      title: '교내 연구실 인턴십 프로그램 신청',
      deadline: iso(now + 9 * D),
      url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=203',
      posted_at: iso(now - 4 * D),
    },
  ];
}

const NOTICE_TITLES: Record<S['NoticeOut']['category'], [string, string][]> = {
  school: [
    [
      '2026학년도 2학기 수강정정 기간 안내',
      '수강정정은 포털 GLS에서 하며, 정정 기간 이후 변경은 불가합니다.',
    ],
    [
      '2026학년도 동계 계절학기 수강신청 안내',
      '동계 계절학기 수강신청 일정과 수강료 납부 방법을 안내합니다.',
    ],
    [
      '학생증(모바일 포함) 재발급 절차 변경 안내',
      '학생증 재발급은 학생지원팀 방문 없이 온라인으로 신청할 수 있습니다.',
    ],
    ['2026 성균 리더십 캠프 참가자 모집', '1박 2일 리더십 캠프 참가자를 선착순 60명 모집합니다.'],
    ['도서관 시험기간 24시간 열람실 운영 안내', '중간고사 기간 동안 중앙도서관 열람실을 24시간 운영합니다.'],
  ],
  department: [
    [
      '소프트웨어학과 졸업평가(인턴십) 증빙 제출 안내',
      '인턴십 수행 학생은 학기 종료 후 14일 안에 증빙을 제출해야 합니다.',
    ],
    ['2027-1 산학협력프로젝트 수요조사', '산학협력프로젝트(SWE2028) 수강 희망 학생은 설문에 응답해 주세요.'],
    ['소프트웨어학과 전공 상담 주간 운영', '지도교수 전공 상담을 11월 셋째 주에 진행합니다.'],
    ['1만라인프로젝트 지정 과목 안내', '1만라인프로젝트 지정 과목과 성적 조건을 다시 안내합니다.'],
  ],
  scholarship: [
    ['2026학년도 2학기 국가장학금 2차 신청', '한국장학재단 홈페이지에서 신청하며 가구원 동의가 필요합니다.'],
    ['교내 근로장학생(SW융합대학 행정실) 모집', '주 10시간 근무 가능한 근로장학생 2명을 모집합니다.'],
    ['삼성 드림클래스 대학생 멘토 장학금 안내', '중학생 대상 교육 봉사 멘토를 모집하며 장학금을 지급합니다.'],
  ],
  club: [
    ['개발 동아리 SKKUDING 신입 부원 모집', '웹·앱 프로젝트를 함께할 신입 부원을 상시 모집합니다.'],
    ['알고리즘 동아리 NPC 겨울 스터디 모집', 'ICPC 대비 겨울방학 알고리즘 스터디 참가자를 모집합니다.'],
    ['보안 동아리 Security-First 신입 모집', 'CTF 대회 준비와 보안 세미나를 함께할 부원을 모집합니다.'],
  ],
  freshman: [
    [
      '신입생 필수: 성균인성교육 온라인 수강 안내',
      '모든 신입생은 학기 중 성균인성교육을 온라인으로 수강해야 합니다.',
    ],
    [
      '신입생 필수: i-Campus 사용법 안내',
      'i-Campus 강의실 입장, 과제 제출, 캘린더 피드 사용법을 안내합니다.',
    ],
    [
      '신입생 필수: 학과 오리엔테이션 자료',
      '학과 교육과정, 졸업요건, 로드맵을 담은 오리엔테이션 자료입니다.',
    ],
  ],
};

export function seedNotices(now: number): S['NoticeOut'][] {
  const out: S['NoticeOut'][] = [];
  let id = 300;
  (Object.keys(NOTICE_TITLES) as S['NoticeOut']['category'][]).forEach((cat) => {
    const base = NOTICE_TITLES[cat];
    // 학교 전체는 더 보기를 시험할 수 있게 25개를 만든다.
    const count = cat === 'school' ? 25 : base.length;
    for (let i = 0; i < count; i++) {
      const [title, summary] = base[i % base.length];
      const round = Math.floor(i / base.length);
      id += 1;
      out.push({
        notice_id: id,
        category: cat,
        title: round ? `${title} (${round + 1}차)` : title,
        summary,
        posted_at: iso(now - (i + 1) * 0.7 * D),
        deadline: i % 2 === 0 ? iso(now + (i + 2) * D) : null,
        url: `https://www.skku.edu/skku/campus/skk_comm/notice01.do?mode=view&articleNo=${id}`,
      });
    }
  });
  return out;
}

export function seedMustKnow(now: number): S['MustKnowItem'][] {
  return [
    {
      notice_id: 301,
      title: '2026학년도 2학기 수강정정 기간 안내',
      summary: '정정 기간 이후에는 과목을 바꿀 수 없어요. GLS에서 직접 신청하세요.',
      deadline: iso(now + 2 * D),
      url: 'https://www.skku.edu/skku/campus/skk_comm/notice01.do?mode=view&articleNo=301',
    },
    {
      notice_id: 312,
      title: '2026학년도 2학기 국가장학금 2차 신청',
      summary: '가구원 정보 제공 동의까지 마쳐야 신청이 끝나요.',
      deadline: iso(now + 12 * D),
      url: 'https://www.kosaf.go.kr',
    },
  ];
}

export function seedCards(now: number): S['CardOut'][] {
  const list: Omit<S['CardOut'], 'ended'>[] = [
    {
      rec_id: 501,
      event_id: 601,
      kind: 'lecture',
      title: '생성형 AI 시대의 소프트웨어 엔지니어링 특강',
      starts_at: iso(now + 3 * D + 5 * H),
      ends_at: iso(now + 3 * D + 7 * H),
      apply_deadline: iso(now + 2 * D),
      place: '제2공학관 26310호',
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=601',
      always_open: false,
      reaction: null,
    },
    {
      rec_id: 502,
      event_id: 602,
      kind: 'event',
      title: '2026 SW중심대학 해커톤',
      starts_at: iso(now + 10 * D),
      ends_at: iso(now + 11 * D),
      apply_deadline: iso(now + 5 * D),
      place: '삼성학술정보관',
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=602',
      always_open: false,
      reaction: 'saved',
    },
    {
      rec_id: 503,
      event_id: 603,
      kind: 'club',
      title: '개발 동아리 SKKUDING 신입 부원 모집',
      starts_at: null,
      ends_at: null,
      apply_deadline: null,
      place: '온라인 지원',
      source_url: 'https://www.skku.edu/skku/campus/skk_comm/notice04.do',
      always_open: true,
      reaction: null,
    },
    {
      rec_id: 504,
      event_id: 604,
      kind: 'lecture',
      title: '머신러닝 연구실 오픈랩 & 대학원 진학 설명회',
      starts_at: iso(now + 6 * D + 6 * H),
      ends_at: iso(now + 6 * D + 8 * H),
      apply_deadline: iso(now + 4 * D),
      place: '제1공학관 21515호',
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=604',
      always_open: false,
      reaction: null,
    },
    {
      rec_id: 505,
      event_id: 605,
      kind: 'event',
      title: '클라우드 네이티브 스터디 데이 (AWS 실습)',
      starts_at: iso(now + 8 * D),
      ends_at: null,
      apply_deadline: iso(now + 7 * D),
      place: '제2공학관 27125호',
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=605',
      always_open: false,
      reaction: null,
    },
    {
      rec_id: 506,
      event_id: 606,
      kind: 'club',
      title: '알고리즘 동아리 NPC 겨울 스터디',
      starts_at: iso(now + 30 * D),
      ends_at: iso(now + 75 * D),
      apply_deadline: iso(now + 14 * D),
      place: '제2공학관 세미나실',
      source_url: 'https://www.skku.edu/skku/campus/skk_comm/notice04.do',
      always_open: false,
      reaction: null,
    },
  ];
  return list.map((c) => ({ ...c, ended: false }));
}

export function seedSavedExtra(now: number): S['CardOut'][] {
  return [
    {
      rec_id: 490,
      event_id: 590,
      kind: 'event',
      title: '2026 가을 진로 박람회',
      starts_at: iso(now - 20 * D),
      ends_at: iso(now - 19 * D),
      apply_deadline: null,
      place: '600주년기념관',
      source_url: 'https://www.skku.edu',
      always_open: false,
      reaction: 'saved',
      ended: true,
    },
  ];
}

export function seedPostings(now: number): S['PostingOut'][] {
  return [
    {
      posting_id: 701,
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=701',
      title: '지능형 시스템 연구실 학부연구생 모집',
      category: 'undergrad_researcher',
      field: '컴퓨터 비전, 멀티모달 학습',
      headcount: '2명',
      apply_method:
        '이력서와 성적표를 첨부해 지도교수 이메일로 보내 주세요. 면담 일정은 개별로 안내합니다. 파이썬과 PyTorch 경험이 있으면 우대합니다.',
      deadline: iso(now + 4 * D),
      status: 'open',
      fetched_at: iso(now - 2 * D),
    },
    {
      posting_id: 702,
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=702',
      title: '분산 시스템 연구실 연구조교(RA) 모집',
      category: 'research_assistant',
      field: '클라우드 스토리지, 분산 데이터베이스',
      headcount: '1명',
      apply_method: '구글 폼 지원서 작성',
      deadline: iso(now + 10 * D),
      status: 'open',
      fetched_at: iso(now - 3 * D),
    },
    {
      posting_id: 703,
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=703',
      title: '2027 동계 학과 인턴십(교내 연구실) 참여자 모집',
      category: 'intern',
      field: '소프트웨어융합대학 전 연구실',
      headcount: '00명',
      apply_method: '학과 사무실 방문 제출',
      deadline: iso(now + 1 * D),
      status: 'open',
      fetched_at: iso(now - 5 * D),
    },
    {
      posting_id: 704,
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=704',
      title: '2027-1 자료구조개론 TA 모집',
      category: 'ta',
      field: '자료구조개론 실습',
      headcount: '3명',
      apply_method: '지원서와 성적증명서를 학과 이메일로 제출',
      deadline: iso(now + 18 * D),
      status: 'open',
      fetched_at: iso(now - 1 * D),
    },
    {
      posting_id: 705,
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=705',
      title: 'LLM 평가 도구 단기 연구 프로젝트 참여자 모집',
      category: 'short_project',
      field: 'LLM 평가, 데이터 구축',
      headcount: '4명 내외',
      apply_method: null,
      deadline: null,
      status: 'open',
      fetched_at: iso(now - 6 * D),
    },
    {
      posting_id: 706,
      source_url: 'https://cse.skku.edu/cse/notice.do?mode=view&articleNo=706',
      title: '보안 연구실 학부연구생 상시 모집',
      category: 'undergrad_researcher',
      field: '시스템 보안, 퍼징',
      headcount: '0명',
      apply_method: '연구실 홈페이지 지원',
      deadline: null,
      status: 'open',
      fetched_at: iso(now - 10 * D),
    },
  ];
}

export function seedLinks(now: number): S['LinkOut'][] {
  const names: [string, string][] = [
    ['학과 홈페이지', 'https://cse.skku.edu'],
    ['i-Campus', 'https://canvas.skku.edu'],
    ['GLS', 'https://www.skku.edu/skku/edu/gls.do'],
    ['학사일정', 'https://www.skku.edu/skku/edu/bachelor/ca_de_schedule01.do'],
    ['졸업 규정', 'https://cse.skku.edu/cse/undergraduate_graduation.do'],
    ['킹고인포', 'https://kingoinfo.skku.edu'],
    ['학교 공지', 'https://www.skku.edu/skku/campus/skk_comm/notice01.do'],
    ['중앙도서관', 'https://lib.skku.edu'],
    ['옛 학과 게시판', 'https://old-cse.skku.edu/board'],
  ];
  return names.map(([name, url], i) => ({
    link_id: 800 + i,
    name,
    url,
    is_alive: name === '옛 학과 게시판' ? false : true,
    last_checked_at: iso(now - 8 * H),
    sort_order: i + 1,
  }));
}

export const GRAD_META: S['GraduationMetaResponse'] = {
  supported: true,
  admission_year: 2024,
  roadmap_supported: true,
  areas: [
    {
      id: 'major_core',
      name: '전공코어',
      group: 'major',
      required_credit: 21,
      input: true,
      rule_id: 'y2024.credit.major_core',
    },
    {
      id: 'major_adv',
      name: '전공심화',
      group: 'major',
      required_credit: 33,
      input: true,
      rule_id: 'y2024.credit.major_adv',
    },
    {
      id: 'major_lab',
      name: '실험실습',
      group: 'major',
      required_credit: 2,
      input: true,
      rule_id: 'y2024.credit.major_lab',
    },
    {
      id: 'major_total',
      name: '전공 총이수',
      group: 'major',
      required_credit: 56,
      input: false,
      rule_id: 'y2024.credit.major_total',
    },
    {
      id: 'lib_leadership',
      name: '성균인성·리더십',
      group: 'liberal',
      required_credit: 2,
      input: true,
      rule_id: 'y2024.credit.lib_leadership',
    },
    {
      id: 'lib_classic',
      name: '고전·명저',
      group: 'liberal',
      required_credit: 3,
      input: true,
      rule_id: 'y2024.credit.lib_classic',
    },
    {
      id: 'lib_comm',
      name: '의사소통',
      group: 'liberal',
      required_credit: 4,
      input: true,
      rule_id: 'y2024.credit.lib_comm',
    },
    {
      id: 'lib_creative',
      name: '창의',
      group: 'liberal',
      required_credit: 3,
      input: true,
      rule_id: 'y2024.credit.lib_creative',
    },
    {
      id: 'lib_global',
      name: '글로벌',
      group: 'liberal',
      required_credit: 4,
      input: true,
      rule_id: 'y2024.credit.lib_global',
    },
    {
      id: 'lib_balance',
      name: '균형교양',
      group: 'liberal',
      required_credit: 6,
      input: true,
      rule_id: 'y2024.credit.lib_balance',
    },
    {
      id: 'lib_science',
      name: '자연과학기반',
      group: 'liberal',
      required_credit: 18,
      input: true,
      rule_id: 'y2024.credit.lib_science',
    },
    {
      id: 'ds',
      name: 'DS 교육과정',
      group: 'ds',
      required_credit: 9,
      input: true,
      rule_id: 'y2024.credit.ds',
    },
    {
      id: 'free',
      name: '자유선택',
      group: 'free',
      required_credit: 0,
      input: true,
      rule_id: 'y2024.credit.free',
    },
    {
      id: 'grad_total',
      name: '졸업 총학점',
      group: 'total',
      required_credit: 130,
      input: false,
      rule_id: 'y2024.credit.grad_total',
    },
  ],
  evaluations: [
    {
      id: 'internship',
      name: '인턴십',
      type: 'self_report',
      self_report: true,
      detail: '외부 기관 4주 이상 또는 교내 연구실 6개월 이상, 학과 확인 필요',
    },
    {
      id: 'industry_project',
      name: '산학협력프로젝트',
      type: 'course',
      self_report: false,
      detail: 'SWE2028 1학점 이수',
    },
    {
      id: 'ten_thousand_lines',
      name: '1만라인프로젝트',
      type: 'grade_courses',
      self_report: false,
      detail: '지정 과목 2과목 이상 B 이상',
    },
    {
      id: 'three_virtues',
      name: '3품인증',
      type: 'self_report',
      self_report: true,
      detail: '인성(필수) + 글로벌/창의/AI/인턴십 중 2개',
    },
  ],
  courses: [
    { code: 'SWE2020', name: '컴퓨터개론', credit: 2, area: 'major_adv', area_verified: true, rec: '1-1' },
    { code: 'SWE2015', name: '자료구조개론', credit: 3, area: 'major_core', area_verified: true, rec: '1-2' },
    {
      code: 'SWE2019',
      name: '디지털논리회로',
      credit: 3,
      area: 'major_adv',
      area_verified: true,
      rec: '1-2',
    },
    {
      code: 'SWE2001',
      name: '시스템프로그램',
      credit: 3,
      area: 'major_core',
      area_verified: true,
      rec: '2-1',
    },
    { code: 'SWE2026', name: '문제해결', credit: 3, area: 'major_adv', area_verified: true, rec: '2-1' },
    {
      code: 'SWE2021',
      name: '오픈소스소프트웨어실습',
      credit: 2,
      area: 'major_lab',
      area_verified: true,
      rec: '2-1',
    },
    {
      code: 'SWE2023',
      name: 'JAVA프로그래밍실습',
      credit: 2,
      area: 'major_lab',
      area_verified: true,
      rec: '2-1',
    },
    { code: 'SWE2016', name: '알고리즘개론', credit: 3, area: 'major_core', area_verified: true, rec: '2-2' },
    {
      code: 'SWE3005',
      name: '컴퓨터구조개론',
      credit: 3,
      area: 'major_core',
      area_verified: true,
      rec: '2-2',
    },
    { code: 'SWE2003', name: '오토마타', credit: 3, area: 'major_adv', area_verified: true, rec: '2-2' },
    {
      code: 'SWE2024',
      name: '시스템프로그래밍실습',
      credit: 2,
      area: 'major_lab',
      area_verified: true,
      rec: '2-2',
    },
    {
      code: 'SWE3006',
      name: '프로그래밍언어',
      credit: 3,
      area: 'major_core',
      area_verified: true,
      rec: '3-1',
    },
    {
      code: 'SWE3003',
      name: '데이터베이스개론',
      credit: 3,
      area: 'major_core',
      area_verified: true,
      rec: '3-1',
    },
    { code: 'SWE3004', name: '운영체제', credit: 3, area: 'major_core', area_verified: true, rec: '3-1' },
    {
      code: 'SWE3026',
      name: '확률과랜덤프로세스',
      credit: 3,
      area: 'major_adv',
      area_verified: true,
      rec: '3-1',
    },
    {
      code: 'SWE3022',
      name: '컴퓨터네트웍개론',
      credit: 3,
      area: 'major_adv',
      area_verified: true,
      rec: '3-2',
    },
    {
      code: 'SWE3002',
      name: '소프트웨어공학개론',
      credit: 3,
      area: 'major_adv',
      area_verified: true,
      rec: '3-2',
    },
    { code: 'SWE3033', name: '인공지능개론', credit: 3, area: 'major_adv', area_verified: true, rec: '3-2' },
    { code: 'SWE3050', name: '머신러닝', credit: 3, area: 'major_adv', area_verified: true, rec: '3-2' },
    {
      code: 'SWE3010',
      name: '컴퓨터그래픽스',
      credit: 3,
      area: 'major_adv',
      area_verified: true,
      rec: '3-2',
    },
    { code: 'SWE3011', name: '정보보호개론', credit: 3, area: 'major_adv', area_verified: true, rec: '3-1' },
    { code: 'SWE3021', name: '웹프로그래밍', credit: 3, area: 'major_adv', area_verified: true, rec: '3-1' },
    {
      code: 'SWE2028',
      name: '산학협력프로젝트',
      credit: 1,
      area: 'major_adv',
      area_verified: false,
      rec: '3학년',
    },
    {
      code: 'TBD-DS01',
      name: '프로그래밍기초와실습(C)',
      credit: 3,
      area: 'ds',
      area_verified: true,
      rec: '1-1',
    },
    {
      code: 'TBD-DS02',
      name: '공학컴퓨터프로그래밍(C++)',
      credit: 3,
      area: 'ds',
      area_verified: true,
      rec: '1-2',
    },
    {
      code: 'TBD-DS03',
      name: '데이터분석과AI기초',
      credit: 3,
      area: 'ds',
      area_verified: true,
      rec: '2학년',
    },
  ],
  max_credits_per_semester: 18,
  max_credits_honors: 21,
  sources: [
    { name: '2026 학사제도 안내', url: 'https://www.skku.edu/skku/edu/bachelor/ca_de_schedule01.do' },
    { name: '학과 졸업요건', url: 'https://cse.skku.edu/cse/undergraduate_graduation.do' },
  ],
};

export function seedTranscript(now: number): S['TranscriptResponse'] {
  const rec = (
    record_id: number,
    course_code: string | null,
    course_name: string | null,
    credit: number,
    semester: string | null,
    area: string,
  ) => ({
    record_id,
    course_code,
    course_name,
    credit,
    semester,
    area,
  });
  return {
    records: [
      rec(1, 'TBD-DS01', '프로그래밍기초와실습(C)', 3, '2024-1', 'ds'),
      rec(2, 'SWE2020', '컴퓨터개론', 2, '2024-1', 'major_adv'),
      rec(3, 'TBD-DS02', '공학컴퓨터프로그래밍(C++)', 3, '2024-2', 'ds'),
      rec(4, 'SWE2015', '자료구조개론', 3, '2024-2', 'major_core'),
      rec(5, 'SWE2019', '디지털논리회로', 3, '2024-2', 'major_adv'),
      rec(6, 'SWE2001', '시스템프로그램', 3, '2025-1', 'major_core'),
      rec(7, 'SWE2021', '오픈소스소프트웨어실습', 2, '2025-1', 'major_lab'),
      rec(8, 'SWE2016', '알고리즘개론', 3, '2025-2', 'major_core'),
      rec(9, null, null, 14, null, 'lib_science'),
      rec(10, null, null, 4, null, 'lib_comm'),
      rec(11, null, null, 2, null, 'lib_leadership'),
      rec(12, null, null, 1, null, 'lib_global'),
    ],
    evaluations: { internship: { done: false }, three_virtues: { done: true } },
    updated_at: new Date(now - 3 * D).toISOString(),
  };
}

export const CITATION: S['Citation'] = {
  rule_id: 'y2024.credit.major_core',
  article: '2026 학사제도 안내 p.38 「2024~2026학번 학과별 전공학점 이수기준표」 소프트웨어학과 전공코어 21',
  source_url: 'https://www.skku.edu/skku/edu/bachelor/ca_de_schedule01.do',
};

export const CITATION_EVAL: S['Citation'] = {
  rule_id: 'y2024.evaluation.ten_thousand_lines',
  article: '소프트웨어학과 졸업평가 지침(25.06.01) 제37조 1만라인프로젝트',
  source_url: 'https://cse.skku.edu/cse/undergraduate_graduation.do',
};

type AreaIn = Omit<S['AreaStatus'], 'needs_check_credit' | 'condition' | 'condition_met'> &
  Partial<S['AreaStatus']>;
const area = (a: AreaIn): S['AreaStatus'] => ({
  needs_check_credit: 0,
  condition: null,
  condition_met: true,
  ...a,
});

export function fakeDiagnosis(): S['Diagnosis'] {
  const areas: AreaIn[] = [
    {
      area: 'major_core',
      name: '전공코어',
      group: 'major',
      required: 21,
      earned: 12,
      remaining: 9,
      rule_id: 'y2024.credit.major_core',
    },
    {
      area: 'major_adv',
      name: '전공심화',
      group: 'major',
      required: 33,
      earned: 5,
      remaining: 28,
      rule_id: 'y2024.credit.major_adv',
      needs_check_credit: 1,
    },
    {
      area: 'major_lab',
      name: '실험실습',
      group: 'major',
      required: 2,
      earned: 2,
      remaining: 0,
      rule_id: 'y2024.credit.major_lab',
    },
    {
      area: 'lib_global',
      name: '글로벌',
      group: 'liberal',
      required: 4,
      earned: 1,
      remaining: 3,
      rule_id: 'y2024.credit.lib_global',
    },
    {
      area: 'lib_balance',
      name: '균형교양',
      group: 'liberal',
      required: 6,
      earned: 0,
      remaining: 6,
      rule_id: 'y2024.credit.lib_balance',
      condition: '3개 영역 중 6학점(최소 2개 영역)',
      condition_met: false,
    },
    {
      area: 'ds',
      name: 'DS 교육과정',
      group: 'ds',
      required: 9,
      earned: 6,
      remaining: 3,
      rule_id: 'y2024.credit.ds',
    },
  ];
  return {
    admission_year: 2024,
    areas: areas.map(area),
    required_courses: [
      { code: 'SWE2015', name: '자료구조개론', status: 'done', rule_id: 'y2024.course.SWE2015' },
      { code: 'SWE2001', name: '시스템프로그램', status: 'done', rule_id: 'y2024.course.SWE2001' },
      { code: 'SWE2016', name: '알고리즘개론', status: 'done', rule_id: 'y2024.course.SWE2016' },
      { code: 'SWE3005', name: '컴퓨터구조개론', status: 'missing', rule_id: 'y2024.course.SWE3005' },
    ],
    evaluations: [
      {
        id: 'internship',
        name: '인턴십',
        applies: true,
        status: 'unmet',
        department_check: false,
        rule_id: 'y2024.evaluation.internship',
        detail: '수행 여부를 표에서 체크해 주세요',
      },
      {
        id: 'industry_project',
        name: '산학협력프로젝트',
        applies: true,
        status: 'unmet',
        department_check: false,
        rule_id: 'y2024.evaluation.industry_project',
        detail: 'SWE2028 미이수',
      },
      {
        id: 'ten_thousand_lines',
        name: '1만라인프로젝트',
        applies: true,
        status: 'needs_check',
        department_check: false,
        rule_id: 'y2024.evaluation.ten_thousand_lines',
        detail: '지정 과목 2과목 이상 B 이상(성적 확인 필요)',
      },
    ],
    total_required: 130,
    total_earned: 46,
    graduation_ready: false,
    course_level: true,
  };
}

export function fakeRoadmap(planId = 'plan-0001'): S['Roadmap'] {
  return {
    plan_id: planId,
    target_semester: '2028-2',
    credits_per_semester: 18,
    articles: ['2026 학사제도 안내 p.38', '소프트웨어학과 졸업평가 지침 제40~42조'],
    semesters: [
      {
        semester: '2027-1',
        total_credit: 18,
        candidates: { major_adv: ['SWE3011', 'SWE3021', 'SWE3033'] },
        courses: [
          {
            code: 'SWE3005',
            name: '컴퓨터구조개론',
            credit: 3,
            area: 'major_core',
            rule_id: 'y2024.course.SWE3005',
            reason: 'required',
            offered: true,
          },
          {
            code: 'SWE3004',
            name: '운영체제',
            credit: 3,
            area: 'major_core',
            rule_id: 'y2024.credit.major_core',
            reason: 'evaluation',
            offered: true,
          },
          {
            code: 'SWE3003',
            name: '데이터베이스개론',
            credit: 3,
            area: 'major_core',
            rule_id: 'y2024.credit.major_core',
            reason: 'evaluation',
            offered: true,
          },
          {
            code: 'SWE3026',
            name: '확률과랜덤프로세스',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: true,
          },
          {
            code: null,
            slot: '교양-글로벌',
            name: '글로벌',
            credit: 3,
            area: 'lib_global',
            rule_id: 'y2024.credit.lib_global',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: 'TBD-DS03',
            name: '데이터분석과AI기초',
            credit: 3,
            area: 'ds',
            rule_id: 'y2024.credit.ds',
            reason: 'area_fill',
            offered: true,
          },
        ],
      },
      {
        semester: '2027-2',
        total_credit: 16,
        candidates: { major_adv: ['SWE3010', 'SWE3011'] },
        courses: [
          {
            code: 'SWE3006',
            name: '프로그래밍언어',
            credit: 3,
            area: 'major_core',
            rule_id: 'y2024.credit.major_core',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: 'SWE3022',
            name: '컴퓨터네트웍개론',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: 'SWE3033',
            name: '인공지능개론',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: 'SWE2028',
            name: '산학협력프로젝트',
            credit: 1,
            area: 'major_adv',
            rule_id: 'y2024.evaluation.industry_project',
            reason: 'evaluation',
            offered: null,
          },
          {
            code: null,
            slot: '균형교양',
            name: '균형교양',
            credit: 6,
            area: 'lib_balance',
            rule_id: 'y2024.credit.lib_balance',
            reason: 'area_fill',
            offered: null,
          },
        ],
      },
      {
        semester: '2028-1',
        total_credit: 18,
        candidates: {},
        courses: [
          {
            code: 'SWE3002',
            name: '소프트웨어공학개론',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: 'SWE3050',
            name: '머신러닝',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: null,
            slot: '자연과학기반',
            name: '자연과학기반',
            credit: 4,
            area: 'lib_science',
            rule_id: 'y2024.credit.lib_science',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: null,
            slot: '자유선택',
            name: '자유선택',
            credit: 8,
            area: 'free',
            rule_id: 'y2024.credit.free',
            reason: 'area_fill',
            offered: null,
          },
        ],
      },
      {
        semester: '2028-2',
        total_credit: 15,
        candidates: {},
        courses: [
          {
            code: 'SWE2026',
            name: '문제해결',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: 'SWE2003',
            name: '오토마타',
            credit: 3,
            area: 'major_adv',
            rule_id: 'y2024.credit.major_adv',
            reason: 'area_fill',
            offered: null,
          },
          {
            code: null,
            slot: '자유선택',
            name: '자유선택',
            credit: 9,
            area: 'free',
            rule_id: 'y2024.credit.free',
            reason: 'area_fill',
            offered: null,
          },
        ],
      },
    ],
  };
}

export function seedMemory(now: number): S['MemoryItem'][] {
  const at = (h: number) => iso(now - h * H);
  return [
    {
      memory_id: 1,
      category: 'academic',
      key: 'student_no',
      value: '2024123456',
      content: '학번 2024123456',
      source: 'signup',
      updated_at: at(24 * 60),
      editable: true,
      deletable: false,
    },
    {
      memory_id: 2,
      category: 'academic',
      key: 'admission_year',
      value: 2024,
      content: '입학년도 2024',
      source: 'signup',
      updated_at: at(24 * 60),
      editable: false,
      deletable: false,
    },
    {
      memory_id: 3,
      category: 'academic',
      key: 'target_semester',
      value: '2028-2',
      content: '목표 졸업 학기 2028년 2학기',
      source: 'chat',
      updated_at: at(30),
      editable: true,
      deletable: true,
    },
    {
      memory_id: 4,
      category: 'academic',
      key: 'credits_per_semester',
      value: 18,
      content: '학기당 18학점',
      source: 'chat',
      updated_at: at(30),
      editable: true,
      deletable: true,
    },
    {
      memory_id: 5,
      category: 'interest',
      key: 'interests',
      value: ['AI·머신러닝', '웹·앱 개발', '연구·대학원'],
      content: 'AI·머신러닝, 웹·앱 개발, 연구·대학원',
      source: 'signup',
      updated_at: at(24 * 60),
      editable: true,
      deletable: true,
    },
    {
      memory_id: 6,
      category: 'preference',
      key: 'kind_order',
      value: ['lecture', 'quiz', 'assignment', 'exam', 'other'],
      content: '오늘의 플랜 순서: 강의 → 퀴즈 → 과제 → 시험 → 기타',
      source: 'setting',
      updated_at: at(24 * 10),
      editable: true,
      deletable: false,
    },
    {
      memory_id: 7,
      category: 'preference',
      key: null,
      value: null,
      content: '포함: 개발 동아리, 제외: 체육 행사',
      source: 'setting',
      updated_at: at(24 * 3),
      editable: true,
      deletable: true,
    },
    {
      memory_id: 8,
      category: 'reaction',
      key: null,
      value: null,
      content: '저장: 2026 SW중심대학 해커톤 / 관심 없음: 게임 동아리 모집',
      source: 'reaction',
      updated_at: at(20),
      editable: false,
      deletable: true,
    },
    {
      memory_id: 9,
      category: 'fact',
      key: null,
      value: null,
      content: 'AI 연구실에 가 보고 싶어 함',
      source: 'chat',
      updated_at: at(48),
      editable: true,
      deletable: true,
    },
    {
      memory_id: 10,
      category: 'academic',
      key: 'evaluation:three_virtues',
      value: { done: true },
      content: '3품인증 수행: 예',
      source: 'user_edit',
      updated_at: at(72),
      editable: false,
      deletable: false,
    },
  ];
}

export function seedHistory(now: number): S['HistoryItem'][] {
  return [
    {
      msg_id: 9001,
      role: 'user',
      content: '졸업까지 뭐가 남았어?',
      created_at: iso(now - 26 * H),
      payload: null,
    },
    {
      msg_id: 9002,
      role: 'assistant',
      content:
        '2024학번 기준으로 졸업까지 영역별 남은 학점은 전공코어 9학점, 글로벌 3학점입니다. 필수 과목 중 SWE3005(컴퓨터구조개론)를 아직 듣지 않았습니다. 1만라인프로젝트는 성적 조건이 있어 확인이 필요합니다.',
      created_at: iso(now - 26 * H + 20_000),
      payload: {
        result: { diagnosis: fakeDiagnosis() },
        citation: { items: [CITATION] },
        needs_check: {
          items: [
            {
              target: 'evaluation:ten_thousand_lines',
              reason: '성적 조건(지정 과목 2과목 이상 B 이상)은 직접 확인하세요',
            },
          ],
        },
        text_source: 'llm',
      },
    },
  ];
}

export function seedMyReports(now: number): S['ReportOut'][] {
  return [
    {
      report_id: 1001,
      msg_id: 8800,
      kind: 'student',
      content: 'SWE2028이 전공심화로 잡혔는데 학과 안내에는 확인이 필요하다고 되어 있어요.',
      status: 'resolved',
      resolution: 'department_exception',
      created_at: iso(now - 9 * D),
      resolved_at: iso(now - 7 * D),
      admin_note: '학과 사무실 확인 결과 개별 승인 대상입니다. 학과에 문의해 주세요.',
      ref_url: null,
    },
    {
      report_id: 1002,
      msg_id: 9002,
      kind: 'student',
      content: '글로벌 영역 학점이 1학점으로 나와요. 영어쓰기 2학점을 들었어요.',
      status: 'open',
      resolution: null,
      created_at: iso(now - 20 * H),
      resolved_at: null,
      admin_note: null,
      ref_url: null,
    },
  ];
}

export function seedAdminReports(now: number): S['AdminReportOut'][] {
  return [
    {
      report_id: 1002,
      msg_id: 9002,
      kind: 'student',
      content: '글로벌 영역 학점이 1학점으로 나와요. 영어쓰기 2학점을 들었어요.',
      status: 'open',
      resolution: null,
      created_at: iso(now - 20 * H),
      resolved_at: null,
      admin_note: null,
      ref_url: CITATION.source_url,
      question: '졸업까지 뭐가 남았어?',
      answer: '2024학번 기준으로 졸업까지 영역별 남은 학점은 전공코어 9학점, 글로벌 3학점입니다.',
      answer_payload: { result: { diagnosis: { total_earned: 46 } } },
    },
    {
      report_id: 1003,
      msg_id: 9100,
      kind: 'auto',
      content:
        'check_claim rule_conflict: SWE2010을 기초교양으로 인정하는 원문이 있음 (y2024.credit.lib_basic)',
      status: 'open',
      resolution: null,
      created_at: iso(now - 5 * H),
      resolved_at: null,
      admin_note: null,
      ref_url: 'https://cse.skku.edu/cse/undergraduate_graduation.do',
      question: 'SWE2010은 기초교양으로 들었어',
      answer: 'SWE2010을 기초교양으로 고치고 다시 진단했어요.',
      answer_payload: null,
    },
    {
      report_id: 1004,
      msg_id: null,
      kind: 'task',
      content: '졸업 규정 페이지가 바뀌었어요: 2026학번 졸업평가 지침 개정안 게시 (grad_change)',
      status: 'open',
      resolution: null,
      created_at: iso(now - 30 * H),
      resolved_at: null,
      admin_note: null,
      ref_url: 'https://cse.skku.edu/cse/undergraduate_graduation.do',
    },
    {
      report_id: 1001,
      msg_id: 8800,
      kind: 'student',
      content: 'SWE2028이 전공심화로 잡혔는데 학과 안내에는 확인이 필요하다고 되어 있어요.',
      status: 'resolved',
      resolution: 'department_exception',
      created_at: iso(now - 9 * D),
      resolved_at: iso(now - 7 * D),
      admin_note: '학과 사무실 확인 결과 개별 승인 대상입니다.',
      ref_url: null,
    },
  ];
}

const METRIC_DEFS: [
  string,
  string,
  number,
  'gte' | 'lte' | 'eq',
  '%' | '건' | '명' | '점',
  boolean,
  number[],
][] = [
  ['M-01', '마감 일시 일치율', 98, 'gte', '%', true, [97, 98, 99, 99, 98.5, 99, 99, 100]],
  ['M-02', '기한 추출 정확도', 90, 'gte', '%', true, [86, 88, 90, 92, 92, 94, 92, 94]],
  ['M-03', '주간 완료율', 85, 'gte', '%', false, [72, 78, 80, 83, 81, 79, 84, 82]],
  ['M-04', '지난 행사 노출', 0, 'eq', '건', false, [0, 0, 0, 1, 0, 0, 0, 0]],
  ['M-05', '카드 저장 비율', 40, 'gte', '%', false, [35, 38, 41, 44, 46, 43, 45, 47]],
  ['M-06', '만족도', 4, 'gte', '점', true, [4.1, 4.2]],
  ['M-07', '진단 일치율', 95, 'gte', '%', true, [95, 95, 100, 100, 100, 100, 100, 100]],
  ['M-08', '근거 조항 정확도', 100, 'eq', '%', true, [100, 100, 100, 100, 100, 100, 100, 100]],
  ['M-09', '진단 일관성', 100, 'eq', '%', false, [100, 100, 100, 100, 100, 100, 100, 100]],
  ['M-10', '로드맵 제약 위반', 0, 'eq', '건', false, [0, 0, 0, 0, 0, 0, 0, 0]],
  ['M-11', '추천 과목 적합률', 100, 'eq', '%', true, [100, 100, 100, 100, 100, 100, 100, 100]],
  ['M-12', '탐색 시간 단축률', 50, 'gte', '%', true, [58]],
  ['M-13', '탐색 정답률', 95, 'gte', '%', true, [93]],
  ['M-14', '주간 활성 사용자', 10, 'gte', '명', false, [4, 7, 9, 12, 13, 14, 12, 15]],
  ['M-15', '재방문율', 50, 'gte', '%', false, [40, 45, 52, 55, 58, 54, 57, 60]],
  ['M-16', '링크 정상률', 99, 'gte', '%', false, [100, 100, 100, 88.9, 100, 100, 100, 88.9]],
  ['M-17', '오류 신고율', 5, 'lte', '%', false, [3, 2.5, 4, 6.2, 3.1, 2.8, 3.3, 2.9]],
];

function weekLabel(now: number, back: number): string {
  const d = new Date(now - back * 7 * D);
  const t = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()));
  const day = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(t.getUTCFullYear(), 0, 1));
  const week = Math.ceil(((t.getTime() - yearStart.getTime()) / D + 1) / 7);
  return `${t.getUTCFullYear()}-W${String(week).padStart(2, '0')}`;
}

export function belowTarget(direction: 'gte' | 'lte' | 'eq', value: number | null, target: number): boolean {
  if (value === null) return false;
  if (direction === 'gte') return value < target;
  if (direction === 'lte') return value > target;
  return value !== target;
}

export function seedMetrics(now: number): S['MetricsResponse'] {
  const metrics = METRIC_DEFS.map(([id, name, target, direction, unit, sampled, values]) => {
    const series = values.map((value, i) => ({
      period: weekLabel(now, values.length - 1 - i),
      value,
      sample: sampled
        ? id === 'M-06' || id === 'M-12' || id === 'M-13'
          ? 10
          : id === 'M-01'
            ? 100
            : id === 'M-02'
              ? 50
              : 20
        : null,
      evaluator: sampled ? '운영자' : null,
      note: null,
    }));
    const latest = series.at(-1)?.value ?? null;
    return {
      id,
      name,
      target,
      direction,
      unit,
      sampled,
      series,
      latest,
      below_target: belowTarget(direction, latest, target),
      improvement_notes: id === 'M-03' ? ['과제 마감 6시간 전 홈 배너 강조 검토'] : [],
    };
  });
  return {
    metrics,
    latency: [
      { group: 'home', p95_ms: 640, count: 1820 },
      { group: 'save', p95_ms: 310, count: 942 },
      { group: 'chat_first', p95_ms: 1180, count: 133 },
      { group: 'chat_total', p95_ms: 9400, count: 133 },
      { group: 'plan_reset', p95_ms: 220, count: 58 },
      { group: 'roadmap_verify', p95_ms: 480, count: 21 },
    ],
  };
}

export function seedAdminNotices(now: number, notices: S['NoticeOut'][]): S['AdminNoticeOut'][] {
  return notices.map((n, i) => {
    const academic = /수강|장학|학사|등록/.test(n.title);
    let must_from: string | null = null;
    let must_to: string | null = null;
    if (n.notice_id === 301 || n.notice_id === 312) {
      must_from = iso(now - 2 * D);
      must_to = iso(now + 5 * D);
    } else if (n.notice_id === 302) {
      must_from = iso(now + 3 * D);
      must_to = iso(now + 10 * D);
    } else if (n.notice_id === 303) {
      must_from = iso(now - 20 * D);
      must_to = iso(now - 10 * D);
    }
    return { ...n, must_from, must_to, is_academic: academic || i % 7 === 0 };
  });
}
