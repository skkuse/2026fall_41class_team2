import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Mail } from 'lucide-react';
import { useEffect, useRef, useState, type ClipboardEvent, type KeyboardEvent } from 'react';
import { useForm } from 'react-hook-form';
import { Navigate, useNavigate, useSearchParams } from 'react-router';
import { z } from 'zod';
import { api, unwrap } from '@/api/client';
import { qk, useMe } from '@/api/queries';
import { isSchoolEmail } from '@/auth/adapter';
import { useAuth } from '@/auth/AuthProvider';
import { FullPageLoading } from '@/auth/RequireAuth';
import { Button } from '@/components/Button';
import { KeyMark } from '@/components/Logo';

export const DOMAIN_ERROR = '학교 이메일(@skku.edu, @g.skku.edu)만 쓸 수 있어요';
export const CODE_ERROR = '코드가 맞지 않거나 시간이 지났어요';
const CODE_TTL = 600;
const RESEND_AFTER = 60;

const emailSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, '학교 이메일을 입력해 주세요')
    .refine((v) => isSchoolEmail(v), DOMAIN_ERROR),
});

function useCountdown(seconds: number, key: number) {
  const [left, setLeft] = useState(seconds);
  useEffect(() => {
    const started = Date.now();
    const id = window.setInterval(() => {
      setLeft(Math.max(0, seconds - Math.floor((Date.now() - started) / 1000)));
    }, 1000);
    return () => window.clearInterval(id);
  }, [seconds, key]);
  return left;
}

export function OtpInput({
  value,
  onChange,
  disabled,
  invalid,
}: {
  value: string;
  onChange: (v: string) => void;
  disabled?: boolean;
  invalid?: boolean;
}) {
  const refs = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length: 6 }, (_, i) => value[i] ?? '');

  const setFrom = (index: number, raw: string) => {
    const clean = raw.replace(/\D/g, '');
    if (!clean) {
      const next = digits.slice();
      next[index] = '';
      onChange(next.join('').slice(0, 6));
      return;
    }
    const next = digits.slice();
    for (let i = 0; i < clean.length && index + i < 6; i++) next[index + i] = clean[i];
    const joined = next.join('');
    onChange(joined.slice(0, 6));
    const focusAt = Math.min(index + clean.length, 5);
    refs.current[focusAt]?.focus();
  };

  const onKeyDown = (i: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !digits[i] && i > 0) {
      refs.current[i - 1]?.focus();
      const next = digits.slice();
      next[i - 1] = '';
      onChange(next.join(''));
      e.preventDefault();
    }
    if (e.key === 'ArrowLeft' && i > 0) refs.current[i - 1]?.focus();
    if (e.key === 'ArrowRight' && i < 5) refs.current[i + 1]?.focus();
  };

  const onPaste = (i: number, e: ClipboardEvent<HTMLInputElement>) => {
    e.preventDefault();
    setFrom(i, e.clipboardData.getData('text'));
  };

  return (
    <div className="flex gap-2" role="group" aria-label="인증 코드 6자리">
      {digits.map((d, i) => (
        <input
          key={i}
          ref={(el) => {
            refs.current[i] = el;
          }}
          aria-label={`인증 코드 ${i + 1}번째 자리`}
          inputMode="numeric"
          autoComplete={i === 0 ? 'one-time-code' : 'off'}
          maxLength={i === 0 ? 6 : 1}
          value={d}
          disabled={disabled}
          aria-invalid={invalid || undefined}
          onChange={(e) => setFrom(i, e.target.value.length > 1 ? e.target.value : e.target.value)}
          onKeyDown={(e) => onKeyDown(i, e)}
          onPaste={(e) => onPaste(i, e)}
          onFocus={(e) => e.target.select()}
          className="field tabular h-12 w-11 px-0 text-center text-[20px] font-semibold"
        />
      ))}
    </div>
  );
}

function CodeStep({ email, onBack }: { email: string; onBack: () => void }) {
  const { adapter } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [sentKey, setSentKey] = useState(0);
  const [resending, setResending] = useState(false);
  const ttl = useCountdown(CODE_TTL, sentKey);
  const resendLeft = Math.max(0, RESEND_AFTER - (CODE_TTL - ttl));
  const submitted = useRef('');

  const verify = async (token: string) => {
    if (verifying || submitted.current === token) return;
    submitted.current = token;
    setVerifying(true);
    setError(null);
    try {
      await adapter.verifyOtp(email, token);
      const me = await qc.fetchQuery({ queryKey: qk.me, queryFn: () => unwrap(api.GET('/api/v1/me')) });
      navigate(me.onboarded ? '/' : '/onboarding', { replace: true });
    } catch {
      setError(CODE_ERROR);
      setVerifying(false);
    }
  };

  const onCodeChange = (v: string) => {
    setCode(v);
    setError(null);
    if (v.length === 6) void verify(v);
    else submitted.current = '';
  };

  const resend = async () => {
    setResending(true);
    try {
      await adapter.sendOtp(email);
      setSentKey((k) => k + 1);
      setCode('');
      submitted.current = '';
      setError(null);
    } catch {
      setError('코드를 보내지 못했어요. 잠시 후 다시 시도해 주세요');
    } finally {
      setResending(false);
    }
  };

  const mm = String(Math.floor(ttl / 60)).padStart(2, '0');
  const ss = String(ttl % 60).padStart(2, '0');

  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (code.length === 6) {
          submitted.current = '';
          void verify(code);
        }
      }}
    >
      <button
        type="button"
        onClick={onBack}
        className="flex items-center gap-1 self-start text-sub text-ink hover:text-green-dk"
      >
        <ArrowLeft className="size-4" aria-hidden /> 이메일 다시 입력
      </button>
      <div>
        <h2 className="text-page font-semibold text-green-dk">인증 코드 입력</h2>
        <p className="mt-1 text-sub text-ink">
          <span className="font-semibold text-green-dk">{email}</span>로 보낸 6자리 코드를 입력해 주세요.
        </p>
      </div>
      <OtpInput value={code} onChange={onCodeChange} disabled={verifying} invalid={!!error} />
      <div className="flex items-center justify-between text-sub">
        <span className="tabular text-ink" aria-live="polite">
          {ttl > 0 ? `남은 시간 ${mm}:${ss}` : '코드 유효 시간이 지났어요'}
        </span>
        <button
          type="button"
          onClick={() => void resend()}
          disabled={resendLeft > 0 || resending}
          className="font-semibold text-green underline-offset-2 hover:underline disabled:text-ink/50 disabled:no-underline"
        >
          {resendLeft > 0 ? `다시 보내기 (${resendLeft}초)` : '다시 보내기'}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-sub text-coral-ink">
          {error}
        </p>
      )}
      <Button type="submit" variant="primary" loading={verifying} disabled={code.length !== 6}>
        확인
      </Button>
    </form>
  );
}

function EmailStep({ onSent, initial }: { onSent: (email: string) => void; initial: string }) {
  const { adapter } = useAuth();
  const [sendError, setSendError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof emailSchema>>({
    resolver: zodResolver(emailSchema),
    defaultValues: { email: initial },
  });

  const onSubmit = handleSubmit(async ({ email }) => {
    setSendError(null);
    try {
      await adapter.sendOtp(email.trim().toLowerCase());
      onSent(email.trim().toLowerCase());
    } catch {
      setSendError('코드를 보내지 못했어요. 잠시 후 다시 시도해 주세요');
    }
  });

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
      <div>
        <h2 className="text-page font-semibold text-green-dk">학교 이메일로 시작하기</h2>
        <p className="mt-1 text-sub text-ink">
          가입과 로그인은 같은 흐름이에요. 메일로 받은 6자리 코드를 입력하면 됩니다.
        </p>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="email" className="text-sub font-semibold">
          학교 이메일
        </label>
        <div className="relative">
          <Mail
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink"
            aria-hidden
          />
          <input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="example@g.skku.edu"
            aria-invalid={!!errors.email || undefined}
            className="field h-11 pl-9"
            {...register('email')}
          />
        </div>
      </div>
      <Button type="submit" variant="primary" loading={isSubmitting} className="h-11">
        인증 코드 받기
      </Button>
      {(errors.email || sendError) && (
        <p role="alert" className="-mt-2 text-sub text-coral-ink">
          {errors.email?.message ?? sendError}
        </p>
      )}
    </form>
  );
}

/** 로그인 `/login` (README 3.1, 12.4). */
export function LoginPage() {
  const { status } = useAuth();
  const [params] = useSearchParams();
  const [email, setEmail] = useState<string | null>(null);
  const [lastEmail, setLastEmail] = useState('');
  const me = useMe(status === 'signedIn' && email === null);

  if (status === 'loading') return <FullPageLoading />;
  if (status === 'signedIn' && email === null) {
    if (me.data) return <Navigate to={me.data.onboarded ? '/' : '/onboarding'} replace />;
    if (me.isPending) return <FullPageLoading />;
  }

  return (
    <div className="flex min-h-full flex-col bg-cream md:flex-row">
      <section
        aria-label="SKKEY 소개"
        className="relative flex flex-col justify-between overflow-hidden bg-green px-10 py-10 text-on-green md:w-[45%] md:px-14 md:py-14"
      >
        <div className="flex items-center gap-2">
          <KeyMark className="h-6" />
          <span className="text-[18px] font-extrabold">SKKEY</span>
        </div>
        <div className="my-12 flex flex-col gap-6">
          <KeyMark className="h-20 w-auto self-start md:h-24" />
          <p className="text-[64px] leading-none font-extrabold tracking-tight md:text-[88px]">SKKEY</p>
          <ul className="flex flex-wrap items-center gap-x-4 gap-y-2 text-title">
            {['할 일', '추천', '졸업 설계'].map((t, i) => (
              <li key={t} className="flex items-center gap-4">
                {i > 0 && <span aria-hidden className="size-1.5 rounded-full bg-amber" />}
                {t}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sub text-on-green/80">소프트웨어학과 학생을 위한 대학생활 종합 지원 시스템</p>
      </section>
      <section className="flex flex-1 items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          {params.get('expired') === '1' && email === null && (
            <p role="status" className="mb-6 rounded-card bg-amber-50 px-4 py-3 text-sub text-amber-ink">
              오랫동안 쓰지 않아 로그아웃되었어요. 다시 로그인해 주세요.
            </p>
          )}
          {email === null ? (
            <EmailStep
              initial={lastEmail}
              onSent={(e) => {
                setLastEmail(e);
                setEmail(e);
              }}
            />
          ) : (
            <CodeStep email={email} onBack={() => setEmail(null)} />
          )}
        </div>
      </section>
    </div>
  );
}
