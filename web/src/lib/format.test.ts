import { describe, expect, it } from "vite-plus/test";
import { fmtDuration, fmtNum, minus } from "./format";

describe("format", () => {
  it("uses a typographic minus", () => {
    expect(minus(-3)).toBe("\u22123");
    expect(fmtNum(-1.234, 1, " dB")).toBe("\u22121.2 dB");
  });
  it("shows a dash for missing values", () => {
    expect(fmtNum(null, 2)).toBe("\u2013");
  });
  it("writes durations in Korean units", () => {
    expect(fmtDuration(12.34)).toBe("12.3초");
    expect(fmtDuration(125)).toBe("2분 5초");
    expect(fmtDuration(3 * 3600 + 7 * 60)).toBe("3시간 7분");
  });
});
