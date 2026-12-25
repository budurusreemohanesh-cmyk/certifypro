import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import type { Kind } from "../api";
import { LINE_HEIGHT, withSamples, type Design, type Item, type Side, type TextItem } from "./design";

const SAMPLE_PHOTO = `data:image/svg+xml,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid slice"><rect width="100" height="100" fill="#dfe3ea"/><circle cx="50" cy="38" r="17" fill="#97a1b0"/><path d="M16 100c0-24 15-38 34-38s34 14 34 38z" fill="#97a1b0"/></svg>',
)}`;

/** Looks like a QR code but says nothing, so nobody tries to scan the editor. */
const SAMPLE_QR = (() => {
  const size = 25;
  const corner = (r: number, c: number) => (r < 8 && c < 8) || (r < 8 && c >= size - 8) || (r >= size - 8 && c < 8);
  let cells = "";
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      if (!corner(r, c) && (r * 7 + c * 13 + r * c * 3) % 5 < 2) cells += `M${c} ${r}h1v1h-1z`;
    }
  }
  const eye = (x: number, y: number) =>
    `<path fill-rule="evenodd" d="M${x} ${y}h7v7h-7zM${x + 1} ${y + 1}v5h5v-5z"/><path d="M${x + 2} ${y + 2}h3v3h-3z"/>`;
  return `data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 27 27"><rect x="-1" y="-1" width="27" height="27" fill="#fff"/><path d="${cells}"/>${eye(0, 0)}${eye(18, 0)}${eye(0, 18)}</svg>`,
  )}`;
})();

let ruler: CanvasRenderingContext2D | null = null;
function fittedSize(item: TextItem, line: string): number {
  ruler ??= document.createElement("canvas").getContext("2d");
  if (!ruler) return item.size;
  ruler.font = `${item.italic ? "italic " : ""}${item.bold ? "bold " : ""}${item.size}px "${item.font}"`;
  const width = ruler.measureText(line).width;
  return width > item.w ? (item.size * item.w) / width : item.size;
}

/** One item. With `sample` it shows example details, without it the tags the server fills in. */
export function ItemView({ item, kind, sample }: { item: Item; kind: Kind; sample: boolean }) {
  const { x, y, w, h } = item;
  switch (item.type) {
    case "text": {
      const anchor = { left: "start", center: "middle", right: "end" }[item.align];
      const at = { left: x, center: x + w / 2, right: x + w }[item.align];
      return (
        <g>
          {item.text.split("\n").map((line, index) => {
            const words = sample ? withSamples(line, kind) : line;
            return (
              <text
                key={index}
                data-max-width={w}
                x={at}
                y={y + item.size * (0.95 + index * LINE_HEIGHT)}
                textAnchor={anchor as "start" | "middle" | "end"}
                fontFamily={item.font}
                // The server shrinks long text the same way when it fills in the real details
                fontSize={sample ? fittedSize(item, words) : item.size}
                fontWeight={item.bold ? 700 : 400}
                fontStyle={item.italic ? "italic" : "normal"}
                fill={item.color}
              >
                {words}
              </text>
            );
          })}
        </g>
      );
    }
    case "photo": {
      const radius = { square: 0, rounded: Math.min(w, h) * 0.1, circle: 0 }[item.shape];
      return (
        <g>
          <clipPath id={`clip-${item.id}`}>
            {item.shape === "circle" ? (
              <ellipse cx={x + w / 2} cy={y + h / 2} rx={w / 2} ry={h / 2} />
            ) : (
              <rect x={x} y={y} width={w} height={h} rx={radius} />
            )}
          </clipPath>
          <image
            href={sample ? SAMPLE_PHOTO : "{{PHOTO}}"}
            x={x}
            y={y}
            width={w}
            height={h}
            preserveAspectRatio="xMidYMid slice"
            clipPath={`url(#clip-${item.id})`}
          />
        </g>
      );
    }
    case "qr":
      return (
        <g>
          <rect x={x} y={y} width={w} height={h} fill="#ffffff" />
          <image href={sample ? SAMPLE_QR : "{{QR_CODE}}"} x={x} y={y} width={w} height={h} />
        </g>
      );
    case "image":
      return (
        <image href={item.src} x={x} y={y} width={w} height={h} preserveAspectRatio={item.fill ? "xMidYMid slice" : "xMidYMid meet"} />
      );
    case "shape": {
      const inset = item.outline / 2;
      const paint = item.outline ? { fill: "none", stroke: item.color, strokeWidth: item.outline } : { fill: item.color };
      return item.shape === "ellipse" ? (
        <ellipse cx={x + w / 2} cy={y + h / 2} rx={Math.max(0, w / 2 - inset)} ry={Math.max(0, h / 2 - inset)} {...paint} />
      ) : (
        <rect
          x={x + inset}
          y={y + inset}
          width={Math.max(0, w - item.outline)}
          height={Math.max(0, h - item.outline)}
          rx={item.radius}
          {...paint}
        />
      );
    }
  }
}

function SideSvg({ design, side, kind }: { design: Design; side: Side; kind: Kind }) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox={`0 0 ${design.width} ${design.height}`} width={design.width} height={design.height}>
      <rect width={design.width} height={design.height} fill={side.background} />
      {side.items.map((item) => (
        <ItemView key={item.id} item={item} kind={kind} sample={false} />
      ))}
    </svg>
  );
}

/** The finished SVG file for one side, made by the same code that draws the editor. */
export function toSvgFile(design: Design, side: Side, kind: Kind, name: string): File {
  const holder = document.createElement("div");
  const root = createRoot(holder);
  flushSync(() => root.render(<SideSvg design={design} side={side} kind={kind} />));
  const svg = new XMLSerializer().serializeToString(holder.querySelector("svg")!);
  root.unmount();
  return new File([svg], `${name}.svg`, { type: "image/svg+xml" });
}
