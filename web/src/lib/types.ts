// Payloads of the csi_motion.py Server-Sent Events (see ../../../csi_motion).

export interface Meta {
  label: string;
  mac: string;
  core: number;
  ss: number;
  nfft: number;
  chanspec: string;
  channel: string;
  chip: string;
  /** subcarrier index of each value in a frame */
  sc: number[];
  window: number;
  threshold: number;
  calib: number;
}

/** the machine csi_motion runs on (live capture only) */
export interface Host {
  iface: string;
  /** Wi-Fi country of the kernel's regulatory domain, e.g. "KR"; null if unknown */
  country: string | null;
}

export interface StreamRow {
  label: string;
  mac: string;
  pps: number;
  selected: boolean;
}

export interface MotionEvent {
  start: number;
  end: number;
  peak: number;
  ongoing?: boolean;
}

export interface Stats {
  t: number;
  pps: number;
  pps_sel: number;
  total: number;
  rssi: number | null;
  classes: StreamRow[];
  score: number | null;
  base: number | null;
  ratio: number | null;
  motion: boolean;
  calibrating: boolean;
  threshold: number;
  outliers: number;
  events: MotionEvent[];
  /** [time, ratio, motion], 1 Hz, last 60 s */
  history: [number, number | null, boolean][];
  parse: { csi: number; other: number; unsupported: number };
  source: string;
  /** samples and events are stored for /api/history */
  history_db: boolean;
}

export interface Frame {
  t: number;
  seq: number;
  rssi: number;
  fc: number;
  /** dB relative to the mean amplitude of the frame, per subcarrier */
  amp: number[];
  /** 10 s mean of amp */
  mean: number[];
  /** radians, linear fit removed */
  phase: number[];
  score: number | null;
  base: number | null;
  ratio: number | null;
  motion: boolean;
  calibrating: boolean;
}

/** [bucket start, mean ratio, max ratio, motion fraction, mean pps, mean rssi, samples] */
export type HistoryPoint = [
  number,
  number | null,
  number | null,
  number | null,
  number | null,
  number | null,
  number,
];

export interface HistoryEvent extends MotionEvent {
  stream: string | null;
}

/** /api/history */
export interface History {
  since: number;
  until: number;
  /** seconds per bucket */
  step: number;
  /** first and last stored sample */
  first: number | null;
  last: number | null;
  threshold: number;
  points: HistoryPoint[];
  events: HistoryEvent[];
  summary: { events: number; motion_seconds: number; samples: number; coverage: number };
}

export interface MotionPoint {
  t: number;
  r: number | null;
  m: boolean;
}

export interface TipRow {
  color?: string;
  value: string;
  name: string;
}

export interface TipContent {
  title: string;
  rows: TipRow[];
}
