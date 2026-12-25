import { LINE_HEIGHT, type Design, type Item } from "./design";

export type Handle = "nw" | "ne" | "sw" | "se" | "w" | "e";
export interface Guide {
  axis: "x" | "y";
  at: number;
}

export const SMALLEST = 12;

const round = (value: number) => Math.round(value * 10) / 10;

export const heightOf = (item: Item) =>
  item.type === "text" ? item.text.split("\n").length * item.size * LINE_HEIGHT : item.h;

/** Moves an item, pulling it onto the page and other items when it comes close. */
export function moveItem(
  item: Item,
  dx: number,
  dy: number,
  design: Design,
  others: Item[],
  reach: number,
): { item: Item; guides: Guide[] } {
  const guides: Guide[] = [];
  const settle = (axis: "x" | "y", start: number, length: number, page: number) => {
    const lines = [0, page / 2, page];
    for (const other of others) {
      const [from, size] = axis === "x" ? [other.x, other.w] : [other.y, heightOf(other)];
      lines.push(from, from + size / 2, from + size);
    }
    let best = { distance: reach, shift: 0, line: NaN };
    for (const edge of [start, start + length / 2, start + length]) {
      for (const line of lines) {
        const distance = Math.abs(line - edge);
        if (distance < best.distance) best = { distance, shift: line - edge, line };
      }
    }
    if (!Number.isNaN(best.line)) guides.push({ axis, at: best.line });
    return round(start + best.shift);
  };
  const x = settle("x", item.x + dx, item.w, design.width);
  const y = settle("y", item.y + dy, heightOf(item), design.height);
  return { item: { ...item, x, y }, guides };
}

/** Resizes from a handle. The opposite side stays where it is. */
export function resizeItem(item: Item, handle: Handle, dx: number, dy: number, free: boolean): Item {
  const west = handle.includes("w");
  const north = handle.includes("n");
  let w = Math.max(SMALLEST, item.w + (west ? -dx : dx));
  let h = handle === "w" || handle === "e" ? item.h : Math.max(SMALLEST, item.h + (north ? -dy : dy));
  const keepsShape = item.type === "qr" || (item.type !== "text" && item.type !== "shape" && !free);
  if (keepsShape) {
    const scale = Math.max(w / item.w, h / item.h);
    w = item.w * scale;
    h = item.h * scale;
  }
  return {
    ...item,
    x: round(west ? item.x + item.w - w : item.x),
    y: round(north ? item.y + item.h - h : item.y),
    w: round(w),
    h: round(h),
  };
}
