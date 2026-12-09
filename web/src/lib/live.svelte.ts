import { pushMotion } from "./motion";
import type { Frame, Host, Meta, MotionPoint, Stats } from "./types";
import { WaterfallBuffer } from "./waterfall";

export const MOTION_SPAN = 60; // seconds in the motion chart
export const WF_ROWS = 240; // frames in the heatmap

export type ConnState = "connecting" | "live" | "down";

/**
 * State of the live data stream. Tiles and tables react to meta and stats;
 * the canvas charts redraw when tick changes and read frame, motion and wf.
 */
export class Live {
  conn = $state<ConnState>("connecting");
  host = $state.raw<Host | null>(null);
  meta = $state.raw<Meta | null>(null);
  stats = $state.raw<Stats | null>(null);
  tick = $state(0);
  frame: Frame | null = null;
  motion: MotionPoint[] = [];
  wf = new WaterfallBuffer(WF_ROWS);

  onHost(h: Host): void {
    this.host = h;
  }

  onMeta(m: Meta): void {
    this.meta = m;
    this.frame = null;
    this.motion = [];
    this.wf.reset(m.sc);
    this.tick++;
  }

  onStats(s: Stats): void {
    if (!this.motion.length && s.history.length) {
      this.motion = s.history.map(([t, r, m]) => ({ t, r, m }));
      this.tick++;
    }
    this.stats = s;
  }

  onFrame(f: Frame): void {
    const sc = this.meta?.sc;
    if (!sc || f.amp.length !== sc.length) return;
    this.frame = f;
    pushMotion(this.motion, { t: f.t, r: f.ratio, m: f.motion }, MOTION_SPAN);
    this.wf.push(
      f.t,
      f.amp.map((v, k) => v - f.mean[k]),
    );
    this.tick++;
  }

  /** Subscribes to the server's event stream; returns the unsubscribe function. */
  connect(url = "events"): () => void {
    const es = new EventSource(url);
    es.addEventListener("open", () => (this.conn = "live"));
    es.addEventListener("error", () => (this.conn = "down"));
    es.addEventListener("host", (e) => this.onHost(JSON.parse(e.data)));
    es.addEventListener("meta", (e) => this.onMeta(JSON.parse(e.data)));
    es.addEventListener("stats", (e) => this.onStats(JSON.parse(e.data)));
    es.addEventListener("frame", (e) => this.onFrame(JSON.parse(e.data)));
    return () => es.close();
  }
}

export const live = new Live();
