import { useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { Kind } from "../api";
import type { Design, Item, Side } from "./design";
import { ItemView } from "./DesignSvg";
import { heightOf, moveItem, resizeItem, type Guide, type Handle } from "./geometry";

const HANDLES: Record<Handle, { at: [number, number]; cursor: string }> = {
  nw: { at: [0, 0], cursor: "nwse-resize" },
  ne: { at: [1, 0], cursor: "nesw-resize" },
  sw: { at: [0, 1], cursor: "nesw-resize" },
  se: { at: [1, 1], cursor: "nwse-resize" },
  w: { at: [0, 0.5], cursor: "ew-resize" },
  e: { at: [1, 0.5], cursor: "ew-resize" },
};

/** The page you drag things around on. Reports a change only when the pointer is released. */
export default function Canvas({
  design,
  side,
  kind,
  selectedId,
  onSelect,
  onChange,
}: {
  design: Design;
  side: Side;
  kind: Kind;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChange: (item: Item) => void;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const [live, setLive] = useState<Item | null>(null);
  const [guides, setGuides] = useState<Guide[]>([]);

  const shown = live ? side.items.map((item) => (item.id === live.id ? live : item)) : side.items;
  const selected = shown.find((item) => item.id === selectedId);
  // Drawn at the same size on screen whatever the zoom
  const unit = design.width / (svg.current?.clientWidth || design.width);

  const start = (event: ReactPointerEvent<SVGElement>, item: Item, handle?: Handle) => {
    if (event.button !== 0) return;
    event.stopPropagation();
    onSelect(item.id);
    if (item.locked) return;
    event.preventDefault();
    svg.current?.focus({ preventScroll: true });

    const scale = design.width / svg.current!.getBoundingClientRect().width;
    const from = { x: event.clientX, y: event.clientY };
    const target = event.currentTarget;
    target.setPointerCapture(event.pointerId);
    const others = side.items.filter((other) => other.id !== item.id);
    let latest: Item | null = null;

    const move = (next: PointerEvent) => {
      const dx = (next.clientX - from.x) * scale;
      const dy = (next.clientY - from.y) * scale;
      // A shaky click is not a drag
      if (!latest && Math.hypot(dx, dy) < 3 * scale) return;
      if (handle) {
        latest = resizeItem(item, handle, dx, dy, next.shiftKey);
      } else {
        const moved = moveItem(item, dx, dy, design, others, next.altKey ? 0 : 6 * scale);
        latest = moved.item;
        setGuides(moved.guides);
      }
      setLive(latest);
    };
    const stop = (next: PointerEvent) => {
      target.removeEventListener("pointermove", move as EventListener);
      target.removeEventListener("pointerup", stop as EventListener);
      target.removeEventListener("pointercancel", stop as EventListener);
      setLive(null);
      setGuides([]);
      if (latest && next.type === "pointerup") onChange(latest);
    };
    target.addEventListener("pointermove", move as EventListener);
    target.addEventListener("pointerup", stop as EventListener);
    target.addEventListener("pointercancel", stop as EventListener);
  };

  return (
    <svg
      ref={svg}
      viewBox={`0 0 ${design.width} ${design.height}`}
      tabIndex={0}
      role="application"
      aria-label="Design canvas. Choose an item in the list of layers, then move it with the arrow keys."
      onPointerDown={() => onSelect(null)}
      className={`block max-h-[calc(100dvh-13rem)] w-full select-none bg-white shadow-md ${selectedId ? "touch-none outline-none" : "touch-pan-y outline-offset-4"}`}
      style={{ aspectRatio: `${design.width} / ${design.height}`, maxWidth: `calc((100dvh - 13rem) * ${design.width / design.height})` }}
    >
      <rect width={design.width} height={design.height} fill={side.background} />
      {shown.map((item) => (
        <g
          key={item.id}
          data-item={item.id}
          onPointerDown={item.locked ? undefined : (event) => start(event, item)}
          style={{ cursor: item.locked ? undefined : "move", pointerEvents: item.locked ? "none" : undefined }}
        >
          {/* Makes gaps between letters and hollow frames easy to grab */}
          {item.type === "text" && <rect x={item.x} y={item.y} width={item.w} height={heightOf(item)} fill="transparent" />}
          <ItemView item={item} kind={kind} sample />
        </g>
      ))}

      {guides.map((guide) => (
        <line
          key={guide.axis}
          x1={guide.axis === "x" ? guide.at : 0}
          x2={guide.axis === "x" ? guide.at : design.width}
          y1={guide.axis === "y" ? guide.at : 0}
          y2={guide.axis === "y" ? guide.at : design.height}
          stroke="#e0338a"
          strokeWidth={unit}
          pointerEvents="none"
        />
      ))}

      {selected && (
        <g>
          <rect
            x={selected.x}
            y={selected.y}
            width={selected.w}
            height={heightOf(selected)}
            fill="none"
            stroke="var(--color-accent)"
            strokeWidth={1.5 * unit}
            strokeDasharray={selected.locked ? `${4 * unit}` : undefined}
            pointerEvents="none"
          />
          {!selected.locked &&
            (Object.keys(HANDLES) as Handle[])
              .filter((handle) => (selected.type === "text") === (handle.length === 1))
              .map((handle) => {
                const { at, cursor } = HANDLES[handle];
                const [cx, cy] = [selected.x + selected.w * at[0], selected.y + heightOf(selected) * at[1]];
                return (
                  <g key={handle} style={{ cursor }} onPointerDown={(event) => start(event, selected, handle)}>
                    {/* A larger invisible target for fingers */}
                    <circle cx={cx} cy={cy} r={14 * unit} fill="transparent" />
                    <circle cx={cx} cy={cy} r={5 * unit} fill="white" stroke="var(--color-accent)" strokeWidth={1.5 * unit} />
                  </g>
                );
              })}
        </g>
      )}
    </svg>
  );
}
