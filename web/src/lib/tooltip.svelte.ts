import type { TipContent } from "./types";

/** The one tooltip of the page, shown next to the pointer or the focused point. */
class Tooltip {
  content = $state.raw<TipContent | null>(null);
  x = $state(0);
  y = $state(0);

  show(content: TipContent, x: number, y: number): void {
    this.content = content;
    this.x = x;
    this.y = y;
  }

  hide(): void {
    this.content = null;
  }
}

export const tooltip = new Tooltip();
