import { TOKENS, divergingLut, type ColorKey, type Colors, type Rgb } from "./colors";

const FALLBACK = Object.fromEntries(Object.keys(TOKENS).map((k) => [k, "#808080"])) as Colors;

/** Resolved chart colors; version changes when the color scheme changes. */
class Palette {
  colors = $state.raw<Colors>(FALLBACK);
  font = "12px system-ui, sans-serif";
  lut = new Uint8ClampedArray(256 * 3);
  version = $state(0);
  #started = false;

  start(): void {
    if (this.#started || typeof document === "undefined") return;
    this.#started = true;
    this.resolve();
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => this.resolve());
  }

  resolve(): void {
    const probe = document.createElement("span");
    probe.hidden = true;
    document.body.append(probe);
    const out = {} as Colors;
    for (const k of Object.keys(TOKENS) as ColorKey[]) {
      probe.style.color = `var(${TOKENS[k]})`;
      out[k] = getComputedStyle(probe).color;
    }
    probe.remove();
    this.font = `12px ${getComputedStyle(document.body).fontFamily}`;
    this.lut = divergingLut(toRgb(out.neg), toRgb(out.mid), toRgb(out.pos));
    this.colors = out;
    this.version++;
  }
}

/** Any CSS color (including oklch and light-dark) as sRGB bytes. */
function toRgb(color: string): Rgb {
  const c = document.createElement("canvas");
  c.width = c.height = 1;
  const ctx = c.getContext("2d", { willReadFrequently: true });
  if (!ctx) return [128, 128, 128];
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 1, 1);
  const d = ctx.getImageData(0, 0, 1, 1).data;
  return [d[0], d[1], d[2]];
}

export const palette = new Palette();
