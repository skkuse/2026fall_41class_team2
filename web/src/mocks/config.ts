/** MSW 실행 설정. 브라우저에서는 ?scenario=, ?role=, ?onboarded=, ?delay= 로 바꾸고 localStorage에 기억한다. */
export const SCENARIOS = [
  'normal',
  'missing_target',
  'infeasible',
  'claim_match_conflict',
  'claim_mismatch',
  'llm_down',
  'timeout',
  'error_midstream',
  'memory_proposal',
] as const;

export type Scenario = (typeof SCENARIOS)[number];

export type MockConfig = {
  scenario: Scenario;
  role: 'student' | 'admin';
  onboarded: boolean;
  /** 응답 지연(ms). 시험에서는 0. */
  latency: number;
  /** SSE 이벤트 사이 지연(ms). 시험에서는 0. */
  streamDelay: number;
  /** timeout 시나리오에서 error(timeout)까지 기다리는 시간(ms). 실제 서버는 20초. */
  timeoutMs: number;
};

export const mockConfig: MockConfig = {
  scenario: 'normal',
  role: 'admin',
  onboarded: true,
  latency: 0,
  streamDelay: 0,
  timeoutMs: 0,
};

const LS = 'skkey-mock';

export function loadBrowserConfig() {
  let stored: Partial<MockConfig>;
  try {
    stored = JSON.parse(localStorage.getItem(LS) ?? '{}') as Partial<MockConfig>;
  } catch {
    stored = {};
  }
  const params = new URLSearchParams(window.location.search);
  const scenario = params.get('scenario');
  if (scenario && (SCENARIOS as readonly string[]).includes(scenario)) stored.scenario = scenario as Scenario;
  const role = params.get('role');
  if (role === 'student' || role === 'admin') stored.role = role;
  const onboarded = params.get('onboarded');
  if (onboarded === '0' || onboarded === '1') stored.onboarded = onboarded === '1';
  const delay = params.get('delay');
  if (delay && /^\d+$/.test(delay)) stored.latency = Number(delay);
  Object.assign(mockConfig, { latency: 250, streamDelay: 180, timeoutMs: 20_000 }, stored);
  try {
    localStorage.setItem(
      LS,
      JSON.stringify({
        scenario: mockConfig.scenario,
        role: mockConfig.role,
        onboarded: mockConfig.onboarded,
        latency: mockConfig.latency,
      }),
    );
  } catch {
    /* 무시 */
  }
}

export function setMockScenario(s: Scenario) {
  mockConfig.scenario = s;
}
