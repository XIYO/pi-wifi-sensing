/** Typographic minus for negative numbers. */
export const minus = (s: string | number): string => String(s).replace("-", "\u2212");

export const fmtSc = (v: number): string => minus(Math.round(v));

export function fmtNum(v: number | null | undefined, digits: number, suffix = ""): string {
  return v == null ? "\u2013" : minus(v.toFixed(digits)) + suffix;
}

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" });

/** Date and time of a unix timestamp in seconds, in the browser's locale. */
export const fmtTime = (t: number): string => dateTime.format(new Date(t * 1000));

export function fmtDuration(sec: number): string {
  if (sec < 60) return `${sec.toFixed(1)}초`;
  const m = Math.floor(sec / 60);
  if (m < 60) return `${m}분 ${Math.round(sec - m * 60)}초`;
  return `${Math.floor(m / 60)}시간 ${m % 60}분`;
}
