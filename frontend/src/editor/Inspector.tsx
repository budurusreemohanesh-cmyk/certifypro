import { useId, type ReactNode } from "react";
import { AlignCenter, AlignLeft, AlignRight, Bold, Italic } from "lucide-react";
import type { Kind } from "../api";
import { inputClass } from "../components/ui";
import { FIELDS, FONTS, type Design, type Item, type TextItem } from "./design";
import { heightOf } from "./geometry";

function Labelled({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1 block text-xs text-muted">
        {label}
      </label>
      {children(id)}
    </div>
  );
}

function NumberField({ label, value, min, max, onChange }: { label: string; value: number; min?: number; max?: number; onChange: (value: number) => void }) {
  return (
    <Labelled label={label}>
      {(id) => (
        <input
          id={id}
          type="number"
          min={min}
          max={max}
          className={`${inputClass} w-full tabular-nums`}
          value={Math.round(value)}
          onChange={(event) => {
            const next = event.target.valueAsNumber;
            if (Number.isFinite(next)) onChange(Math.min(max ?? 5000, Math.max(min ?? -5000, next)));
          }}
        />
      )}
    </Labelled>
  );
}

export function ColorField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <Labelled label={label}>
      {(id) => (
        <div className="flex items-center gap-2">
          <input id={id} type="color" className="h-9 w-12 cursor-pointer rounded-md border border-field/60 bg-white p-1" value={value} onChange={(event) => onChange(event.target.value)} />
          <span className="text-xs uppercase text-muted">{value}</span>
        </div>
      )}
    </Labelled>
  );
}

const toggleClass = (on: boolean) =>
  `grid size-9 place-items-center rounded-md border ${on ? "border-accent bg-accent-soft text-accent-strong" : "border-line hover:bg-panel"}`;

function TextControls({ item, kind, change }: { item: TextItem; kind: Kind; change: (patch: Partial<TextItem>) => void }) {
  return (
    <>
      <Labelled label="Text">
        {(id) => (
          <textarea
            id={id}
            rows={Math.min(5, item.text.split("\n").length + 1)}
            className={`${inputClass} w-full`}
            value={item.text}
            onChange={(event) => change({ text: event.target.value })}
          />
        )}
      </Labelled>
      <Labelled label="Add a detail to this text">
        {(id) => (
          <select
            id={id}
            className={`${inputClass} w-full`}
            value=""
            onChange={(event) => change({ text: `${item.text}${item.text && !item.text.endsWith(" ") ? " " : ""}{{${event.target.value}}}` })}
          >
            <option value="">Choose</option>
            {FIELDS[kind].map((field) => (
              <option key={field.tag} value={field.tag}>
                {field.label}
              </option>
            ))}
          </select>
        )}
      </Labelled>
      <div className="grid grid-cols-[minmax(0,1fr)_5rem] gap-2">
        <Labelled label="Font">
          {(id) => (
            <select id={id} className={`${inputClass} w-full`} value={item.font} onChange={(event) => change({ font: event.target.value })}>
              {FONTS.map((font) => (
                <option key={font}>{font}</option>
              ))}
            </select>
          )}
        </Labelled>
        <NumberField label="Size" min={6} max={300} value={item.size} onChange={(size) => change({ size })} />
      </div>
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div className="flex gap-1">
          <button type="button" className={toggleClass(item.bold)} aria-pressed={item.bold} aria-label="Bold" title="Bold" onClick={() => change({ bold: !item.bold })}>
            <Bold className="size-4" aria-hidden />
          </button>
          <button type="button" className={toggleClass(item.italic)} aria-pressed={item.italic} aria-label="Italic" title="Italic" onClick={() => change({ italic: !item.italic })}>
            <Italic className="size-4" aria-hidden />
          </button>
        </div>
        <div role="group" aria-label="Alignment" className="flex gap-1">
          {([["left", AlignLeft], ["center", AlignCenter], ["right", AlignRight]] as const).map(([align, Icon]) => (
            <button key={align} type="button" className={toggleClass(item.align === align)} aria-pressed={item.align === align} aria-label={`Align ${align}`} title={`Align ${align}`} onClick={() => change({ align })}>
              <Icon className="size-4" aria-hidden />
            </button>
          ))}
        </div>
      </div>
      <ColorField label="Colour" value={item.color} onChange={(color) => change({ color })} />
      <p className="text-xs text-muted">Text that is too long for the box shrinks to fit.</p>
    </>
  );
}

/** Exact settings for the selected item. Everything dragging can do is possible here too. */
export default function Inspector({
  item,
  kind,
  design,
  onChange,
}: {
  item: Item;
  kind: Kind;
  design: Design;
  onChange: (item: Item, key: string) => void;
}) {
  const change = (patch: Partial<Item>) => onChange({ ...item, ...patch } as Item, `${item.id}:${Object.keys(patch).join()}`);
  return (
    <div className="space-y-4">
      {item.type === "text" && <TextControls item={item} kind={kind} change={change} />}
      {item.type === "photo" && (
        <>
          <Labelled label="Shape">
            {(id) => (
              <select id={id} className={`${inputClass} w-full`} value={item.shape} onChange={(event) => change({ shape: event.target.value as typeof item.shape })}>
                <option value="square">Square corners</option>
                <option value="rounded">Rounded corners</option>
                <option value="circle">Circle</option>
              </select>
            )}
          </Labelled>
          <p className="text-xs text-muted">Each person's own photo goes here. You upload them when you make a batch.</p>
        </>
      )}
      {item.type === "qr" && <p className="text-xs text-muted">Opens the page that proves this is genuine. Keep it at least 2 cm wide when printed.</p>}
      {item.type === "image" && (
        <label className="flex items-center gap-2">
          <input type="checkbox" className="size-4 accent-accent" checked={item.fill} onChange={(event) => change({ fill: event.target.checked })} />
          Crop to fill the box
        </label>
      )}
      {item.type === "shape" && (
        <>
          <ColorField label="Colour" value={item.color} onChange={(color) => change({ color })} />
          <div className="grid grid-cols-2 gap-2">
            <NumberField label="Outline (0 = filled)" min={0} max={100} value={item.outline} onChange={(outline) => change({ outline })} />
            {item.shape === "rectangle" && <NumberField label="Rounded corners" min={0} max={500} value={item.radius} onChange={(radius) => change({ radius })} />}
          </div>
        </>
      )}
      <fieldset>
        <legend className="mb-2 font-medium">Position and size</legend>
        <div className="grid grid-cols-2 gap-2">
          <NumberField label="From left" value={item.x} onChange={(x) => change({ x })} />
          <NumberField label="From top" value={item.y} onChange={(y) => change({ y })} />
          <NumberField label="Width" min={12} value={item.w} onChange={(w) => change(item.type === "qr" ? { w, h: w } : { w })} />
          {item.type !== "text" && <NumberField label="Height" min={12} value={item.h} onChange={(h) => change(item.type === "qr" ? { w: h, h } : { h })} />}
        </div>
        <div className="mt-2 flex flex-wrap gap-2 text-xs font-medium text-accent">
          <button type="button" className="min-h-8 hover:underline" onClick={() => change({ x: (design.width - item.w) / 2 })}>
            Centre across
          </button>
          <button type="button" className="min-h-8 hover:underline" onClick={() => change({ y: (design.height - heightOf(item)) / 2 })}>
            Centre down
          </button>
        </div>
      </fieldset>
    </div>
  );
}
