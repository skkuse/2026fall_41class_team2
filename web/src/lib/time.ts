import { addDays, differenceInCalendarDays, getISOWeek, getISOWeekYear } from 'date-fns';
import { formatInTimeZone, fromZonedTime, toZonedTime } from 'date-fns-tz';
import { ko } from 'date-fns/locale';

/** 모든 시각은 한국 표준시로 보여준다 (README 0-6). */
export const TZ = 'Asia/Seoul';

const toDate = (v: string | Date) => (typeof v === 'string' ? new Date(v) : v);

export function kstDateKey(v: string | Date): string {
  return formatInTimeZone(toDate(v), TZ, 'yyyy-MM-dd');
}

/** "오늘 23:59", "내일 09:00", "11/14(금) 18:00" */
export function formatDue(v: string | Date, now: Date = new Date()): string {
  const d = toDate(v);
  const time = formatInTimeZone(d, TZ, 'HH:mm');
  const diff = kstDayDiff(d, now);
  if (diff === 0) return `오늘 ${time}`;
  if (diff === 1) return `내일 ${time}`;
  if (diff === -1) return `어제 ${time}`;
  return `${formatInTimeZone(d, TZ, 'M/d(EEE)', { locale: ko })} ${time}`;
}

/** "11/14(금)" */
export function formatShortDate(v: string | Date): string {
  return formatInTimeZone(toDate(v), TZ, 'M/d(EEE)', { locale: ko });
}

/** "2026.11.12" */
export function formatDate(v: string | Date): string {
  return formatInTimeZone(toDate(v), TZ, 'yyyy.MM.dd');
}

/** "11/12 09:17" */
export function formatDateTime(v: string | Date): string {
  return formatInTimeZone(toDate(v), TZ, 'M/d HH:mm');
}

/** "2026.11.12 09:17" */
export function formatFullDateTime(v: string | Date): string {
  return formatInTimeZone(toDate(v), TZ, 'yyyy.MM.dd HH:mm');
}

/** 홈 머리의 "11월 12일 수요일" */
export function formatHomeDate(now: Date = new Date()): string {
  return formatInTimeZone(now, TZ, 'M월 d일 EEEE', { locale: ko });
}

/** KST 날짜 차이(일). 양수면 미래. */
export function kstDayDiff(v: string | Date, now: Date = new Date()): number {
  return differenceInCalendarDays(toZonedTime(toDate(v), TZ), toZonedTime(now, TZ));
}

/** 남은 시간 "3시간 남음" / "2일 지남" / "곧 마감" */
export function formatRemaining(v: string | Date, now: Date = new Date()): string {
  const ms = toDate(v).getTime() - now.getTime();
  const past = ms < 0;
  const abs = Math.abs(ms);
  const min = Math.floor(abs / 60000);
  const hour = Math.floor(min / 60);
  const day = Math.floor(hour / 24);
  let text: string;
  if (day >= 1) text = `${day}일`;
  else if (hour >= 1) text = `${hour}시간`;
  else if (min >= 1) text = `${min}분`;
  else return past ? '방금 지남' : '곧 마감';
  return `${text} ${past ? '지남' : '남음'}`;
}

/** "10분 전" */
export function formatRelative(v: string | Date, now: Date = new Date()): string {
  const ms = now.getTime() - toDate(v).getTime();
  const min = Math.floor(ms / 60000);
  if (min < 1) return '방금';
  if (min < 60) return `${min}분 전`;
  const hour = Math.floor(min / 60);
  if (hour < 24) return `${hour}시간 전`;
  const day = Math.floor(hour / 24);
  if (day < 7) return `${day}일 전`;
  return formatShortDate(v);
}

/** 생성 시각 표기 "오늘 05:07 생성" */
export function formatGenerated(v: string | Date, now: Date = new Date()): string {
  return `${formatDue(v, now)} 생성`;
}

/** D-n 표기 */
export function formatDday(v: string | Date, now: Date = new Date()): string {
  const diff = kstDayDiff(v, now);
  if (diff === 0) return 'D-day';
  if (diff > 0) return `D-${diff}`;
  return `D+${-diff}`;
}

/** 분 → "4시간 30분" */
export function formatMinutes(total: number): string {
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h && m) return `${h}시간 ${m}분`;
  if (h) return `${h}시간`;
  return `${m}분`;
}

/** KST 날짜("2026-11-14")와 시각("18:00") → UTC ISO */
export function kstInputToIso(date: string, time: string): string {
  return fromZonedTime(`${date}T${time}:00`, TZ).toISOString();
}

/** ISO → datetime-local 입력 값(KST) "2026-11-14T18:00" */
export function isoToKstInput(v: string | Date): string {
  return formatInTimeZone(toDate(v), TZ, "yyyy-MM-dd'T'HH:mm");
}

/** datetime-local(KST) 값 → UTC ISO */
export function kstLocalToIso(local: string): string {
  return fromZonedTime(local.length === 16 ? `${local}:00` : local, TZ).toISOString();
}

export function kstToday(now: Date = new Date()): string {
  return formatInTimeZone(now, TZ, 'yyyy-MM-dd');
}

export function kstTomorrow(now: Date = new Date()): string {
  return formatInTimeZone(addDays(now, 1), TZ, 'yyyy-MM-dd');
}

/** 지표 기간 "2026-W46" (KST 기준 ISO 주) */
export function isoWeekPeriod(now: Date = new Date()): string {
  const z = toZonedTime(now, TZ);
  return `${getISOWeekYear(z)}-W${String(getISOWeek(z)).padStart(2, '0')}`;
}

/** 학기 "2030-1" → "2030년 1학기" */
export function formatSemester(s: string | null | undefined): string {
  if (!s) return '';
  const m = /^(\d{4})-([12])$/.exec(s);
  return m ? `${m[1]}년 ${m[2]}학기` : s;
}
