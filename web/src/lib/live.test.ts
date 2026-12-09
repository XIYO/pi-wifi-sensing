import { describe, expect, it } from "vite-plus/test";
import { Live } from "./live.svelte";
import type { Frame, Meta, Stats } from "./types";

const meta: Meta = {
  label: "20 MHz (36/20)",
  mac: "02:00:00:00:00:01",
  core: 0,
  ss: 0,
  nfft: 64,
  chanspec: "0xd024",
  channel: "36/20",
  chip: "bcm43455c0",
  sc: [-2, -1, 1, 2],
  window: 1,
  threshold: 2,
  calib: 10,
};

const frame = (t: number, amp = [1, 2, 3, 4]): Frame => ({
  t,
  seq: 0,
  rssi: -55,
  fc: 0x88,
  amp,
  mean: [1, 1, 1, 1],
  phase: [0, 0, 0, 0],
  score: 0.01,
  base: 0.01,
  ratio: 1,
  motion: false,
  calibrating: false,
});

describe("Live", () => {
  it("ignores frames until it knows the stream", () => {
    const l = new Live();
    l.onFrame(frame(1));
    expect(l.frame).toBeNull();
    expect(l.tick).toBe(0);
  });

  it("feeds frames to the motion series and the heatmap", () => {
    const l = new Live();
    l.onMeta(meta);
    l.onFrame(frame(1));
    l.onFrame(frame(2));
    expect(l.frame?.t).toBe(2);
    expect(l.motion.map((p) => p.t)).toEqual([1, 2]);
    expect(l.wf.count).toBe(2);
    expect(l.wf.value(0, 0)?.v).toBe(0); // amp - mean
  });

  it("drops frames of another stream size", () => {
    const l = new Live();
    l.onMeta(meta);
    l.onFrame(frame(1, [1, 2]));
    expect(l.frame).toBeNull();
  });

  it("starts the motion series from the history in stats", () => {
    const l = new Live();
    l.onStats({
      history: [
        [1, null, false],
        [2, 1.5, false],
        [3, 4, true],
      ],
    } as Stats);
    expect(l.motion).toEqual([
      { t: 1, r: null, m: false },
      { t: 2, r: 1.5, m: false },
      { t: 3, r: 4, m: true },
    ]);
  });

  it("starts over on a new stream", () => {
    const l = new Live();
    l.onMeta(meta);
    l.onFrame(frame(1));
    l.onMeta({ ...meta, label: "other" });
    expect(l.frame).toBeNull();
    expect(l.motion).toEqual([]);
    expect(l.wf.count).toBe(0);
  });
});

describe("Live host", () => {
  it("keeps the Wi-Fi country", () => {
    const l = new Live();
    expect(l.host).toBeNull();
    l.onHost({ iface: "wlan0", country: "KR" });
    expect(l.host?.country).toBe("KR");
  });
});
