import type { Kind } from "../api";

/** What the editor saves. The server keeps it next to the finished SVG so a design can be edited again. */
export interface Design {
  version: 1;
  width: number;
  height: number;
  sides: { front: Side; back?: Side };
}

export type SideName = "front" | "back";

export interface Side {
  background: string;
  items: Item[]; // drawn in order, the last one on top
}

interface Box {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  locked?: boolean;
}

export interface TextItem extends Box {
  type: "text";
  text: string;
  font: string;
  size: number;
  bold: boolean;
  italic: boolean;
  color: string;
  align: "left" | "center" | "right";
}
export interface PhotoItem extends Box {
  type: "photo";
  shape: "square" | "rounded" | "circle";
}
export interface QrItem extends Box {
  type: "qr";
}
export interface ImageItem extends Box {
  type: "image";
  src: string;
  fill: boolean; // cover the box instead of fitting inside it
}
export interface ShapeItem extends Box {
  type: "shape";
  shape: "rectangle" | "ellipse";
  color: string;
  outline: number; // 0 means filled
  radius: number;
}
export type Item = TextItem | PhotoItem | QrItem | ImageItem | ShapeItem;

/** Fonts that look the same here and on a Linux server, which uses equally sized replacements. */
export const FONTS = ["Arial", "Calibri", "Cambria", "Georgia", "Times New Roman", "Courier New"];

export const LINE_HEIGHT = 1.25;

export interface Field {
  tag: string;
  label: string;
  sample: string;
}

const COMMON: Field[] = [{ tag: "NAME", label: "Name", sample: "Asha Rao" }];
export const FIELDS: Record<Kind, Field[]> = {
  "id-card": [
    ...COMMON,
    { tag: "EVENT_NAME", label: "Event name", sample: "Robo Fest 2026" },
    { tag: "TEAM_NAME", label: "Team", sample: "Circuit Breakers" },
    { tag: "ROLE", label: "Role or pass type", sample: "Participant" },
    { tag: "COLLEGE", label: "College or organisation", sample: "City College" },
    { tag: "PARTICIPANT_ID", label: "Card ID", sample: "ROBO-000001" },
    { tag: "REGISTRATION_ID", label: "Registration ID", sample: "REG-0001" },
    { tag: "SEAT_NO", label: "Seat number", sample: "A-12" },
    { tag: "PHONE", label: "Phone", sample: "00000 00000" },
  ],
  certificate: [
    ...COMMON,
    { tag: "EVENT_NAME", label: "Event name", sample: "Python Workshop" },
    { tag: "CERTIFICATE_ID", label: "Certificate ID", sample: "PYTHON-WORKSHOP-2026-000001" },
    { tag: "ISSUED_DATE", label: "Issue date", sample: "2026-12-25" },
    { tag: "VERIFICATION_URL", label: "Verification link", sample: "https://example.com/verify/…" },
  ],
};

export const TAG = /\{\{\s*([A-Za-z0-9_]+)\s*\}\}/g;

export const humanize = (tag: string) => {
  const words = tag.replace(/_+/g, " ").trim().toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** Turns "Blood group" into BLOOD_GROUP. */
export const toTag = (label: string) =>
  label
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");

export function withSamples(text: string, kind: Kind): string {
  return text.replace(TAG, (_, tag: string) => FIELDS[kind].find((field) => field.tag === tag)?.sample ?? humanize(tag));
}

export const newId = () => `i${Math.random().toString(36).slice(2, 10)}`;

const text = (
  words: string,
  x: number,
  y: number,
  w: number,
  size: number,
  options: Partial<TextItem> = {},
): TextItem => ({
  id: newId(),
  type: "text",
  text: words,
  x,
  y,
  w,
  h: size * LINE_HEIGHT,
  size,
  font: "Arial",
  bold: false,
  italic: false,
  color: "#15181e",
  align: "left",
  ...options,
});
const block = (x: number, y: number, w: number, h: number, color: string, options: Partial<ShapeItem> = {}): ShapeItem => ({
  id: newId(),
  type: "shape",
  shape: "rectangle",
  x,
  y,
  w,
  h,
  color,
  outline: 0,
  radius: 0,
  ...options,
});

export function starterDesign(kind: Kind, landscape: boolean): Design {
  const white = { color: "#ffffff" };
  const middle = { align: "center" as const };
  if (kind === "certificate") {
    const [width, height] = landscape ? [1188, 840] : [840, 1188];
    const top = landscape ? 0 : 150;
    const w = width - 200;
    return {
      version: 1,
      width,
      height,
      sides: {
        front: {
          background: "#ffffff",
          items: [
            block(30, 30, width - 60, height - 60, "#16325c", { outline: 4 }),
            text("Certificate of Completion", 100, 120 + top, w, 52, { ...middle, font: "Georgia", bold: true, color: "#16325c" }),
            text("This is proudly presented to", 100, 236 + top, w, 24, { ...middle, font: "Georgia", italic: true, color: "#59616e" }),
            text("{{NAME}}", 100, 300 + top, w, 64, { ...middle, font: "Georgia", bold: true }),
            block(width / 2 - 200, 396 + top, 400, 2, "#e0a526"),
            text("for completing", 100, 420 + top, w, 24, { ...middle, font: "Georgia", italic: true, color: "#59616e" }),
            text("{{EVENT_NAME}}", 100, 466 + top, w, 36, { ...middle, font: "Georgia", bold: true }),
            text("{{ISSUED_DATE}}", 100, height - 190, 260, 20),
            text("Date", 100, height - 162, 260, 16, { color: "#59616e" }),
            text("{{CERTIFICATE_ID}}", width - 480, height - 110, 380, 14, { align: "right", color: "#59616e" }),
            { id: newId(), type: "qr", x: width - 220, y: height - 240, w: 120, h: 120 },
          ],
        },
      },
    };
  }
  const [width, height] = landscape ? [860, 540] : [540, 860];
  const qr = 280;
  const front: Item[] = landscape
    ? [
        block(0, 0, width, 120, "#16325c"),
        text("{{EVENT_NAME}}", 40, 38, width - 80, 34, { ...white, bold: true }),
        { id: newId(), type: "photo", shape: "rounded", x: 40, y: 160, w: 240, h: 300 },
        text("{{NAME}}", 320, 180, 500, 44, { bold: true }),
        text("{{TEAM_NAME}}", 320, 250, 500, 26, { color: "#59616e" }),
        text("{{COLLEGE}}", 320, 292, 500, 22, { color: "#59616e" }),
        block(320, 400, 300, 60, "#e0a526", { radius: 8 }),
        text("{{ROLE}}", 330, 414, 280, 26, { ...middle, bold: true }),
      ]
    : [
        block(0, 0, width, 300, "#16325c"),
        block(225, 28, 90, 18, "#ffffff", { radius: 9 }),
        text("{{EVENT_NAME}}", 40, 86, width - 80, 34, { ...white, ...middle, bold: true }),
        { id: newId(), type: "photo", shape: "circle", x: 150, y: 170, w: 240, h: 240 },
        text("{{NAME}}", 40, 450, width - 80, 44, { ...middle, bold: true }),
        text("{{TEAM_NAME}}", 40, 520, width - 80, 26, { ...middle, color: "#59616e" }),
        text("{{COLLEGE}}", 40, 562, width - 80, 22, { ...middle, color: "#59616e" }),
        block(0, 760, width, 100, "#e0a526"),
        text("{{ROLE}}", 40, 788, width - 80, 34, { ...middle, bold: true }),
      ];
  const qrTop = (height - qr) / 2 - 40;
  return {
    version: 1,
    width,
    height,
    sides: {
      front: { background: "#ffffff", items: front },
      back: {
        background: "#ffffff",
        items: [
          text("Scan to verify this card", 40, qrTop - 60, width - 80, 26, { ...middle, bold: true }),
          { id: newId(), type: "qr", x: (width - qr) / 2, y: qrTop, w: qr, h: qr },
          text("{{PARTICIPANT_ID}}", 40, qrTop + qr + 20, width - 80, 24, { ...middle, bold: true }),
          text("If found, please return this card to the organisers.", 40, height - 80, width - 80, 18, {
            ...middle,
            color: "#59616e",
          }),
        ],
      },
    },
  };
}

/** Keeps uploads small and turns them into something that can live inside the design. */
export async function readImage(file: File): Promise<{ src: string; width: number; height: number }> {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    // An SVG without a size reports 0
    const [w, h] = [image.naturalWidth || 1000, image.naturalHeight || 1000];
    const scale = Math.min(1, 2000 / Math.max(w, h));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));
    const context = canvas.getContext("2d", { willReadFrequently: true })!;
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    let seeThrough = false;
    if (file.type !== "image/jpeg") {
      const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
      for (let i = 3; i < data.length && !seeThrough; i += 4) seeThrough = data[i] < 255;
    }
    const src = seeThrough ? canvas.toDataURL("image/png") : canvas.toDataURL("image/jpeg", 0.9);
    return { src, width: canvas.width, height: canvas.height };
  } catch {
    throw new Error(`${file.name} can't be opened. Use a PNG, JPG or SVG image.`);
  } finally {
    URL.revokeObjectURL(url);
  }
}
