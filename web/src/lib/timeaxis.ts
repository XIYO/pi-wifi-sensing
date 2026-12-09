// Ticks at round local times for a time axis in unix seconds.

const STEPS = [
  60,
  120,
  300,
  600,
  900,
  1800,
  3600,
  2 * 3600,
  3 * 3600,
  6 * 3600,
  12 * 3600,
  86400,
  2 * 86400,
  7 * 86400,
];

const clock = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const dayHour = new Intl.DateTimeFormat(undefined, {
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  hourCycle: "h23",
});
const day = new Intl.DateTimeFormat(undefined, { month: "numeric", day: "numeric" });

export interface TimeAxis {
  step: number;
  ticks: number[];
  format: (t: number) => string;
}

/** Seconds to add to a unix time to get local wall-clock seconds. */
const localShift = (t: number): number => -new Date(t * 1000).getTimezoneOffset() * 60;

/** The smallest round step that keeps labels at least minPx apart. */
export function timeAxis(since: number, until: number, pw: number, minPx = 90): TimeAxis {
  const span = Math.max(1, until - since);
  const most = Math.max(2, Math.floor(pw / minPx));
  const step = STEPS.find((s) => span / s <= most) ?? STEPS[STEPS.length - 1];
  const shift = localShift(since);
  const ticks: number[] = [];
  for (let t = Math.ceil((since + shift) / step) * step - shift; t <= until; t += step)
    ticks.push(t);
  const f = step >= 86400 ? day : span > 86400 ? dayHour : clock;
  return { step, ticks, format: (t) => f.format(new Date(t * 1000)) };
}
