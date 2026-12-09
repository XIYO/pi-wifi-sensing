/**
 * Ring buffer of per-subcarrier values, one row per frame, newest row first.
 * Row y = 0 is the newest. seq counts pushes and gen counts resets, so a
 * painter can tell which rows it has not drawn yet.
 */
export class WaterfallBuffer {
  readonly rows: number;
  lo = 0;
  cols = 1;
  sc: number[] = [];
  vals = new Float32Array(1);
  ts = new Float64Array(1);
  head = 0;
  count = 0;
  seq = 0;
  gen = 0;

  constructor(rows: number) {
    this.rows = rows;
    this.reset([]);
  }

  reset(sc: number[]): void {
    this.sc = sc;
    this.lo = sc.length ? sc[0] : 0;
    this.cols = sc.length ? sc[sc.length - 1] - this.lo + 1 : 1;
    this.vals = new Float32Array(this.cols * this.rows).fill(Number.NaN);
    this.ts = new Float64Array(this.rows).fill(Number.NaN);
    this.head = 0;
    this.count = 0;
    this.seq = 0;
    this.gen++;
  }

  /** Storage row of display row y. */
  ring(y: number): number {
    return (this.head - y + this.rows) % this.rows;
  }

  push(t: number, values: ArrayLike<number>): void {
    this.head = (this.head + 1) % this.rows;
    this.count = Math.min(this.rows, this.count + 1);
    const base = this.head * this.cols;
    this.vals.fill(Number.NaN, base, base + this.cols);
    for (let k = 0; k < this.sc.length; k++) this.vals[base + this.sc[k] - this.lo] = values[k];
    this.ts[this.head] = t;
    this.seq++;
  }

  row(y: number): Float32Array {
    const base = this.ring(y) * this.cols;
    return this.vals.subarray(base, base + this.cols);
  }

  value(col: number, y: number): { v: number; t: number; sc: number } | null {
    if (y < 0 || y >= this.count || col < 0 || col >= this.cols) return null;
    const v = this.vals[this.ring(y) * this.cols + col];
    return Number.isNaN(v) ? null : { v, t: this.ts[this.ring(y)], sc: this.lo + col };
  }

  /** Seconds between the newest and the oldest stored row. */
  span(): number {
    return this.count > 1 ? this.ts[this.ring(0)] - this.ts[this.ring(this.count - 1)] : 0;
  }
}
