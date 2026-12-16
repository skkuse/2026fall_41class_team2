import { Check, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { toast } from 'sonner';
import { errorMessage } from '@/api/errors';
import { useInterests, useMe, useOnboarding } from '@/api/queries';
import { useAuth } from '@/auth/AuthProvider';
import { Button } from '@/components/Button';
import { ErrorState } from '@/components/ErrorState';
import { Logo } from '@/components/Logo';
import { Skeleton } from '@/components/Skeleton';
import { cn } from '@/lib/cn';

const STEPS = ['이메일', '인증', '동의', '가입 질문'];

export const CONSENT_ROWS: { item: string; purpose: string; keep: string }[] = [
  { item: '학교 이메일', purpose: '로그인과 계정 확인', keep: '탈퇴·졸업 시 삭제' },
  { item: '학번(입학년도)', purpose: '졸업요건 진단, 학사 마감 할 일', keep: '탈퇴·졸업 시 삭제' },
  { item: '관심 분야', purpose: '맞춤 행사 추천', keep: '탈퇴·졸업 시 삭제' },
  { item: '이수 내역', purpose: '졸업요건 진단과 로드맵', keep: '탈퇴·졸업 시 삭제' },
  {
    item: '할 일과 i-Campus 일정 파일 주소',
    purpose: '할 일 관리 (주소는 암호화해 저장)',
    keep: '탈퇴·졸업 시 삭제',
  },
  { item: '추천 반응', purpose: '맞춤 행사 추천', keep: '탈퇴·졸업 시 삭제' },
  { item: '졸업요건 대화', purpose: '졸업요건 진단', keep: '탈퇴·졸업 시 삭제' },
];

export const STUDENT_NO_RE = /^20\d{8}$/;

function StepIndicator({ current }: { current: number }) {
  return (
    <ol className="flex items-center gap-2" aria-label="가입 단계">
      {STEPS.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li key={label} className="flex items-center gap-2" aria-current={active ? 'step' : undefined}>
            {i > 0 && (
              <span aria-hidden className={cn('h-px w-6 sm:w-10', done || active ? 'bg-green' : 'bg-line')} />
            )}
            <span
              className={cn(
                'flex size-7 items-center justify-center rounded-full text-cap font-semibold',
                done && 'bg-green text-on-green',
                active && 'bg-amber text-green-dk',
                !done && !active && 'border border-line bg-paper text-ink',
              )}
            >
              {done ? <Check className="size-4" aria-label="완료" /> : i + 1}
            </span>
            <span className={cn('text-sub', active ? 'font-semibold text-green-dk' : 'text-ink')}>
              {label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function ConsentStep({
  agreed,
  setAgreed,
  onNext,
}: {
  agreed: boolean;
  setAgreed: (v: boolean) => void;
  onNext: () => void;
}) {
  return (
    <div className="flex flex-col gap-5">
      <div>
        <h2 className="text-page font-semibold">개인정보 수집·이용 동의</h2>
        <p className="mt-1 text-sub text-ink">
          SKKEY가 모으는 정보와 쓰는 곳, 보관 기간이에요. 동의해야 가입이 끝나요.
        </p>
      </div>
      <div className="overflow-hidden rounded-card border border-line">
        <table className="w-full text-left text-sub">
          <thead className="bg-green-50 text-green-dk">
            <tr>
              <th scope="col" className="px-3 py-2 font-semibold">
                항목
              </th>
              <th scope="col" className="px-3 py-2 font-semibold">
                목적
              </th>
              <th scope="col" className="px-3 py-2 font-semibold">
                보관
              </th>
            </tr>
          </thead>
          <tbody>
            {CONSENT_ROWS.map((r) => (
              <tr key={r.item} className="border-t border-line">
                <td className="px-3 py-2 font-semibold text-green-dk">{r.item}</td>
                <td className="px-3 py-2 text-ink">{r.purpose}</td>
                <td className="px-3 py-2 text-ink">{r.keep}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="border-t border-line bg-paper px-3 py-2 text-cap text-ink">
          백업에 남은 데이터는 7일 보관이 끝나면 사라져요. 탈퇴는 ‘내 기억’ 화면 아래에서 할 수 있어요.
        </p>
      </div>
      <div
        className="flex gap-3 rounded-card bg-amber-50 px-4 py-3 text-sub text-amber-ink"
        role="note"
        aria-label="LLM 처리 안내"
      >
        <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
        <div>
          <p className="font-semibold">LLM 처리 안내</p>
          <p>
            추천과 졸업요건 설명을 만들 때 <strong>본인 데이터만</strong> 이름·이메일 없이 외부 LLM
            API(OpenAI)로 보내요. OpenAI는 API 입력을 모델 학습에 쓰지 않지만, 남용 감시를 위해 최대 30일
            보관할 수 있어요.
          </p>
        </div>
      </div>
      <label className="flex cursor-pointer items-center gap-2 text-body font-semibold">
        <input
          type="checkbox"
          className="size-4"
          checked={agreed}
          onChange={(e) => setAgreed(e.target.checked)}
        />
        모두 확인했고 동의합니다
      </label>
      <Button variant="primary" disabled={!agreed} onClick={onNext} className="self-end">
        다음
      </Button>
    </div>
  );
}

function QuestionsStep({ onBack }: { onBack: () => void }) {
  const navigate = useNavigate();
  const interests = useInterests();
  const onboarding = useOnboarding();
  const [studentNo, setStudentNo] = useState('');
  const [touched, setTouched] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  const validNo = STUDENT_NO_RE.test(studentNo);
  const year = validNo ? studentNo.slice(0, 4) : null;
  const canSubmit = validNo && picked.length >= 1 && picked.length <= 5;

  const toggle = (it: string) => {
    setPicked((p) => (p.includes(it) ? p.filter((x) => x !== it) : p.length >= 5 ? p : [...p, it]));
  };

  const submit = () => {
    setTouched(true);
    if (!canSubmit) return;
    setError(null);
    onboarding.mutate(
      { consent: true, student_no: studentNo, interests: picked },
      {
        onSuccess: () => {
          toast.success('가입되었습니다');
          navigate('/', { replace: true });
        },
        onError: (e) => setError(errorMessage(e)),
      },
    );
  };

  return (
    <form
      className="flex flex-col gap-6"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      noValidate
    >
      <div>
        <h2 className="text-page font-semibold">가입 질문</h2>
        <p className="mt-1 text-sub text-ink">
          학번은 졸업 규정을 고르는 데, 관심 분야는 첫 추천 카드를 만드는 데 써요.
        </p>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="student-no" className="text-sub font-semibold">
          학번
        </label>
        <div className="flex items-center gap-3">
          <input
            id="student-no"
            inputMode="numeric"
            maxLength={10}
            placeholder="2026123456"
            value={studentNo}
            onChange={(e) => setStudentNo(e.target.value.replace(/\D/g, '').slice(0, 10))}
            onBlur={() => setTouched(true)}
            aria-invalid={(touched && !validNo) || undefined}
            aria-describedby="student-no-hint"
            className="field tabular max-w-56"
          />
          {year && (
            <span className="rounded-badge bg-green-50 px-3 py-1 text-sub font-semibold text-green-dk">
              {year}학번
            </span>
          )}
        </div>
        <p
          id="student-no-hint"
          className={cn('text-cap', touched && !validNo ? 'text-coral-ink' : 'text-ink')}
        >
          {touched && !validNo
            ? '학번은 20으로 시작하는 10자리 숫자예요'
            : '10자리 숫자. 앞 4자리가 입학년도예요.'}
        </p>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sub font-semibold">
          관심 분야 <span className="font-normal text-ink">(1~5개, {picked.length}/5)</span>
        </legend>
        {interests.isPending ? (
          <div role="status" aria-label="관심 분야 불러오는 중" className="flex flex-wrap gap-2">
            {Array.from({ length: 12 }, (_, i) => (
              <Skeleton key={i} className="h-8 w-24 rounded-badge" />
            ))}
          </div>
        ) : interests.isError ? (
          <ErrorState onRetry={() => void interests.refetch()} />
        ) : (
          <div className="flex flex-wrap gap-2">
            {interests.data.interests.map((it) => {
              const on = picked.includes(it);
              return (
                <button
                  key={it}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(it)}
                  disabled={!on && picked.length >= 5}
                  className={cn(
                    'h-8 rounded-badge border px-3 text-sub font-semibold transition-colors disabled:opacity-40',
                    on
                      ? 'border-green bg-green text-on-green'
                      : 'border-line bg-paper text-green-dk hover:bg-green-50',
                  )}
                >
                  {it}
                </button>
              );
            })}
          </div>
        )}
        {touched && picked.length === 0 && (
          <p className="text-cap text-coral-ink">관심 분야를 하나 이상 골라 주세요</p>
        )}
      </fieldset>
      {error && (
        <p role="alert" className="rounded-card bg-coral-50 px-4 py-3 text-sub text-coral-ink">
          {error}
        </p>
      )}
      <div className="flex justify-between">
        <Button variant="ghost" onClick={onBack}>
          이전
        </Button>
        <Button type="submit" variant="primary" loading={onboarding.isPending} disabled={!canSubmit}>
          등록
        </Button>
      </div>
    </form>
  );
}

/** 가입 `/onboarding`: 4단계 중 ③ 동의 ④ 가입 질문 (README 3.1, 12.4). */
export function OnboardingPage() {
  const { data: me } = useMe();
  const { signOut } = useAuth();
  const [step, setStep] = useState<2 | 3>(2);
  const [agreed, setAgreed] = useState(false);

  return (
    <div className="min-h-full bg-cream">
      <header className="flex items-center gap-3 border-b border-line px-6 py-4">
        <Logo />
        <span className="ml-auto text-sub text-ink">{me?.email}</span>
        <Button size="sm" variant="ghost" onClick={() => void signOut()}>
          다른 계정으로 로그인
        </Button>
      </header>
      <main className="mx-auto flex max-w-2xl flex-col gap-8 px-6 py-10">
        <StepIndicator current={step} />
        <div className="rounded-panel border border-line bg-paper p-6 shadow-panel">
          {step === 2 ? (
            <ConsentStep agreed={agreed} setAgreed={setAgreed} onNext={() => setStep(3)} />
          ) : (
            <QuestionsStep onBack={() => setStep(2)} />
          )}
        </div>
      </main>
    </div>
  );
}
