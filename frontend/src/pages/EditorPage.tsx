import { useCallback, useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  Circle,
  Copy,
  ImagePlus,
  Lock,
  QrCode,
  Redo2,
  Square,
  Trash2,
  Type,
  Undo2,
  Unlock,
  UserSquare,
  Wallpaper,
} from "lucide-react";
import { getTemplate, saveDesign, type ApiError, type Kind } from "../api";
import { Button, inputClass, Loading, LoadError, Notice } from "../components/ui";
import Canvas from "../editor/Canvas";
import { FIELDS, LINE_HEIGHT, newId, readImage, starterDesign, toTag, withSamples, type Design, type Item, type SideName } from "../editor/design";
import { toSvgFile } from "../editor/DesignSvg";
import { heightOf } from "../editor/geometry";
import Inspector, { ColorField } from "../editor/Inspector";
import { useLoad } from "../util";

export default function EditorPage() {
  const params = useParams();
  const [query] = useSearchParams();
  const kind: Kind = (params.kind ?? query.get("kind")) === "certificate" ? "certificate" : "id-card";
  const landscape = query.get("layout") ? query.get("layout") === "landscape" : kind === "certificate";
  const { data, error, reload } = useLoad(async () => {
    if (!params.templateId) return { name: "", design: starterDesign(kind, landscape) };
    const template = await getTemplate(kind, params.templateId);
    if (!template.design) throw new Error("This design was uploaded as a file, so it can't be edited here.");
    return { name: template.name, design: template.design };
  }, [params.templateId, kind, landscape]);

  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading label="Opening the design" />;
  return <Editor key={params.templateId ?? "new"} kind={kind} templateId={params.templateId} initial={data} />;
}

const iconButton = "grid size-9 shrink-0 place-items-center rounded-md hover:bg-panel disabled:cursor-not-allowed disabled:opacity-40";

function Editor({ kind, templateId, initial }: { kind: Kind; templateId?: string; initial: { name: string; design: Design } }) {
  const navigate = useNavigate();
  const [name, setName] = useState(initial.name);
  const [history, setHistory] = useState({ past: [] as Design[], now: initial.design, future: [] as Design[] });
  const [sideName, setSideName] = useState<SideName>("front");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [locked, setLocked] = useState(false);
  const lastChange = useRef({ key: "", at: 0 });
  const design = history.now;
  const side = design.sides[sideName]!;
  const selected = side.items.find((item) => item.id === selectedId);

  /** Repeated changes to one setting count as a single step to undo. */
  const update = useCallback((next: (design: Design) => Design, key = "") => {
    const at = Date.now();
    const same = key !== "" && key === lastChange.current.key && at - lastChange.current.at < 800;
    lastChange.current = { key, at };
    setHistory(({ past, now }) => ({ past: same ? past : [...past.slice(-99), now], now: next(now), future: [] }));
    setDirty(true);
  }, []);

  const changeItems = (change: (items: Item[]) => Item[], key?: string) =>
    update((now) => ({ ...now, sides: { ...now.sides, [sideName]: { ...now.sides[sideName]!, items: change(now.sides[sideName]!.items) } } }), key);
  const changeItem = (item: Item, key?: string) => changeItems((items) => items.map((other) => (other.id === item.id ? item : other)), key);
  const add = (item: Item, atBottom = false) => {
    changeItems((items) => (atBottom ? [item, ...items] : [...items, item]));
    setSelectedId(item.id);
  };
  const remove = (id: string) => {
    changeItems((items) => items.filter((item) => item.id !== id));
    setSelectedId(null);
  };
  const duplicate = (item: Item) => add({ ...item, id: newId(), x: item.x + 16, y: item.y + 16, locked: false });
  const reorder = (id: string, by: 1 | -1) =>
    changeItems((items) => {
      const from = items.findIndex((item) => item.id === id);
      const to = from + by;
      if (to < 0 || to >= items.length) return items;
      const next = [...items];
      [next[from], next[to]] = [next[to], next[from]];
      return next;
    });

  const undo = () =>
    setHistory(({ past, now, future }) => (past.length ? { past: past.slice(0, -1), now: past[past.length - 1], future: [now, ...future] } : { past, now, future }));
  const redo = () =>
    setHistory(({ past, now, future }) => (future.length ? { past: [...past, now], now: future[0], future: future.slice(1) } : { past, now, future }));

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const onKeyDown = (event: KeyboardEvent) => {
    const typing = (event.target as HTMLElement).closest("input, textarea, select");
    const command = event.ctrlKey || event.metaKey;
    if (command && !typing && event.key.toLowerCase() === "z") {
      event.preventDefault();
      (event.shiftKey ? redo : undo)();
    } else if (command && !typing && event.key.toLowerCase() === "y") {
      event.preventDefault();
      redo();
    } else if (command && !typing && event.key.toLowerCase() === "d" && selected) {
      event.preventDefault();
      duplicate(selected);
    } else if (!typing && selected && event.key === "Escape") {
      setSelectedId(null);
    } else if (!typing && selected && !selected.locked && (event.key === "Delete" || event.key === "Backspace")) {
      event.preventDefault();
      remove(selected.id);
    } else if (!typing && selected && !selected.locked && event.key.startsWith("Arrow")) {
      event.preventDefault();
      const step = event.shiftKey ? 10 : 1;
      const [dx, dy] = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[event.key] ?? [0, 0];
      changeItem({ ...selected, x: selected.x + dx, y: selected.y + dy }, `${selected.id}:arrows`);
    }
  };

  const addText = (text: string) => {
    const size = Math.round(design.width / 18);
    const w = Math.round(design.width * 0.7);
    const h = size * LINE_HEIGHT;
    add({
      id: newId(), type: "text", text, x: (design.width - w) / 2, y: (design.height - h) / 2, w, h, size,
      font: "Arial", bold: false, italic: false, color: "#15181e", align: "center",
    });
  };
  const addSquare = (type: "photo" | "qr" | "rectangle" | "ellipse") => {
    const size = Math.round(Math.min(design.width, design.height) * 0.4);
    const box = { id: newId(), x: (design.width - size) / 2, y: (design.height - size) / 2, w: size, h: size };
    if (type === "photo") add({ ...box, type, shape: "rounded" });
    else if (type === "qr") add({ ...box, type });
    else add({ ...box, type: "shape", shape: type, color: "#1f4bb8", outline: 0, radius: 0 });
  };
  const addImage = async (event: ChangeEvent<HTMLInputElement>, background: boolean) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setProblem("");
    try {
      const image = await readImage(file);
      if (background) {
        add({ id: newId(), type: "image", src: image.src, fill: true, locked: true, x: 0, y: 0, w: design.width, h: design.height }, true);
      } else {
        const scale = Math.min((design.width * 0.5) / image.width, (design.height * 0.5) / image.height);
        const [w, h] = [image.width * scale, image.height * scale];
        add({ id: newId(), type: "image", src: image.src, fill: false, x: (design.width - w) / 2, y: (design.height - h) / 2, w, h });
      }
    } catch (failure) {
      setProblem((failure as Error).message);
    }
  };

  const save = async (asNew: boolean) => {
    if (!name.trim()) {
      setProblem("Give the design a name first.");
      document.getElementById("design-name")?.focus();
      return;
    }
    setBusy(true);
    setProblem("");
    try {
      const files = {
        front: toSvgFile(design, design.sides.front, kind, "front"),
        back: design.sides.back && toSvgFile(design, design.sides.back, kind, "back"),
      };
      const id = await saveDesign(kind, asNew ? undefined : templateId, name.trim(), design, files);
      setDirty(false);
      setLocked(false);
      // Wait for the leave warning to be switched off
      setTimeout(() => navigate(`/templates?saved=${id}`));
    } catch (failure) {
      const { status, message } = failure as ApiError;
      setLocked(status === 409);
      setProblem(message);
    } finally {
      setBusy(false);
    }
  };

  const describe = (item: Item) =>
    ({
      text: item.type === "text" ? withSamples(item.text, kind).split("\n")[0] || "Empty text" : "",
      photo: "Photo",
      qr: "QR code",
      image: item.locked ? "Background picture" : "Picture",
      shape: item.type === "shape" && item.shape === "ellipse" ? "Ellipse" : "Rectangle",
    })[item.type];

  const addButton = "flex min-h-9 w-full items-center gap-2.5 whitespace-nowrap rounded-md px-2.5 text-left md:w-auto xl:w-full font-medium hover:bg-panel focus-within:outline-2 focus-within:outline-accent";

  return (
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions
    <div onKeyDown={onKeyDown}>
      <title>{`${name || "New design"} | CertifyPro`}</title>
      <div className="mb-4 flex flex-wrap items-center gap-2 border-b border-line pb-4">
        <Link
          to="/templates"
          aria-label="Back to designs"
          className={iconButton}
          onClick={(event) => {
            if (dirty && !window.confirm("Leave without saving this design?")) event.preventDefault();
          }}
        >
          <ChevronLeft className="size-5" aria-hidden />
        </Link>
        <h1 className="sr-only">Design editor</h1>
        <input
          id="design-name"
          aria-label="Design name"
          placeholder="Name this design"
          maxLength={255}
          className={`${inputClass} w-full max-w-64 flex-1 basis-40 font-medium`}
          value={name}
          onChange={(event) => {
            setName(event.target.value);
            setDirty(true);
            setProblem("");
          }}
        />
        <button type="button" className={iconButton} aria-label="Undo" title="Undo (Ctrl+Z)" disabled={!history.past.length} onClick={undo}>
          <Undo2 className="size-4" aria-hidden />
        </button>
        <button type="button" className={iconButton} aria-label="Redo" title="Redo (Ctrl+Y)" disabled={!history.future.length} onClick={redo}>
          <Redo2 className="size-4" aria-hidden />
        </button>
        {design.sides.back && (
          <div role="group" aria-label="Card side" className="inline-flex rounded-md bg-panel p-0.5 ring-1 ring-line">
            {(["front", "back"] as const).map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={sideName === option}
                onClick={() => {
                  setSideName(option);
                  setSelectedId(null);
                }}
                className={`min-h-8 rounded px-3 font-medium ${sideName === option ? "bg-white shadow-xs ring-1 ring-line" : "text-muted hover:text-ink"}`}
              >
                {option === "front" ? "Front" : "Back"}
              </button>
            ))}
          </div>
        )}
        <Button variant="primary" className="ml-auto" busy={busy} onClick={() => save(false)}>
          Save design
        </Button>
      </div>

      {problem && (
        <Notice
          tone="error"
          className="mb-4"
          action={
            locked ? (
              <Button busy={busy} onClick={() => save(true)}>
                Save as new design
              </Button>
            ) : undefined
          }
        >
          {problem}
        </Notice>
      )}

      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_16rem] xl:grid-cols-[13.5rem_minmax(0,1fr)_17rem]">
        <section aria-label="Add" className="order-2 rounded-xl border border-line bg-white px-2 py-3 md:order-1 md:col-span-2 xl:order-none xl:col-span-1 xl:self-start">
          <h2 className="mb-1 px-2.5 text-xs font-medium text-muted">Add</h2>
          <div className="grid grid-cols-2 gap-0.5 md:flex md:flex-wrap xl:grid xl:grid-cols-1">
            <button type="button" className={addButton} onClick={() => addText("Your text")}>
              <Type className="size-4 text-accent" aria-hidden /> Text
            </button>
            {kind === "id-card" && (
              <button type="button" className={addButton} onClick={() => addSquare("photo")}>
                <UserSquare className="size-4 text-accent" aria-hidden /> Photo
              </button>
            )}
            <button type="button" className={addButton} onClick={() => addSquare("qr")}>
              <QrCode className="size-4 text-accent" aria-hidden /> QR code
            </button>
            <label className={addButton}>
              <ImagePlus className="size-4 text-accent" aria-hidden /> Picture or logo
              <input type="file" accept="image/*" className="sr-only" onChange={(event) => addImage(event, false)} />
            </label>
            <label className={addButton}>
              <Wallpaper className="size-4 text-accent" aria-hidden /> Background
              <input type="file" accept="image/*" className="sr-only" onChange={(event) => addImage(event, true)} />
            </label>
            <button type="button" className={addButton} onClick={() => addSquare("rectangle")}>
              <Square className="size-4 text-accent" aria-hidden /> Rectangle
            </button>
            <button type="button" className={addButton} onClick={() => addSquare("ellipse")}>
              <Circle className="size-4 text-accent" aria-hidden /> Ellipse
            </button>
          </div>
          <h2 className="mb-1 mt-3 px-2.5 xl:mt-5 text-xs font-medium text-muted">Details that change</h2>
          <div className="grid grid-cols-2 gap-0.5 md:flex md:flex-wrap xl:grid xl:grid-cols-1">
            {FIELDS[kind].map((field) => (
              <button key={field.tag} type="button" className={addButton} onClick={() => addText(`{{${field.tag}}}`)}>
                {field.label}
              </button>
            ))}
            <OtherColumn onAdd={(tag) => addText(`{{${tag}}}`)} />
          </div>
        </section>

        <div className="order-1 flex items-start justify-center self-start rounded-xl border border-line bg-line/50 p-4 sm:p-6 md:order-2 xl:sticky xl:top-4 xl:order-none">
          <Canvas design={design} side={side} kind={kind} selectedId={selectedId} onSelect={setSelectedId} onChange={(item) => changeItem(item)} />
        </div>

        <aside className="order-3 space-y-6 rounded-xl border border-line bg-white p-4 xl:order-none">
          <section aria-label="Settings">
            {selected ? (
              <>
                <div className="mb-3 flex items-center gap-1">
                  <h2 className="min-w-0 flex-1 truncate font-medium">{describe(selected)}</h2>
                  <button type="button" className={iconButton} aria-label="Duplicate" title="Duplicate (Ctrl+D)" onClick={() => duplicate(selected)}>
                    <Copy className="size-4" aria-hidden />
                  </button>
                  <button
                    type="button"
                    className={iconButton}
                    aria-label={selected.locked ? "Unlock" : "Lock in place"}
                    title={selected.locked ? "Unlock" : "Lock in place"}
                    onClick={() => changeItem({ ...selected, locked: !selected.locked })}
                  >
                    {selected.locked ? <Lock className="size-4" aria-hidden /> : <Unlock className="size-4" aria-hidden />}
                  </button>
                  <button type="button" className={`${iconButton} text-bad`} aria-label="Delete" title="Delete" onClick={() => remove(selected.id)}>
                    <Trash2 className="size-4" aria-hidden />
                  </button>
                </div>
                <Inspector item={selected} kind={kind} design={design} onChange={changeItem} />
              </>
            ) : (
              <>
                <h2 className="mb-3 font-medium">{kind === "certificate" ? "Page" : `Card ${sideName}`}</h2>
                <ColorField
                  label="Background colour"
                  value={side.background}
                  onChange={(background) =>
                    update((now) => ({ ...now, sides: { ...now.sides, [sideName]: { ...now.sides[sideName]!, background } } }), "background")
                  }
                />
                <p className="mt-3 text-xs text-muted">Click anything on the design to change it, or drag it to move it. Names and photos shown here are examples.</p>
              </>
            )}
          </section>
          <section aria-label="Layers">
            <h2 className="mb-1 font-medium">Layers</h2>
            <ul className="max-h-72 overflow-y-auto rounded-md border border-line p-1">
              {[...side.items].reverse().map((item, index) => (
                <li key={item.id} className={`flex items-center rounded ${item.id === selectedId ? "bg-accent-soft" : ""}`}>
                  <button type="button" aria-pressed={item.id === selectedId} className="min-h-9 min-w-0 flex-1 truncate px-2 text-left" onClick={() => setSelectedId(item.id)}>
                    {describe(item)}
                  </button>
                  {item.id === selectedId && (
                    <>
                      <button type="button" className={iconButton} aria-label="Bring forward" title="Bring forward" disabled={index === 0} onClick={() => reorder(item.id, 1)}>
                        <ArrowUp className="size-4" aria-hidden />
                      </button>
                      <button type="button" className={iconButton} aria-label="Send backward" title="Send backward" disabled={index === side.items.length - 1} onClick={() => reorder(item.id, -1)}>
                        <ArrowDown className="size-4" aria-hidden />
                      </button>
                    </>
                  )}
                </li>
              ))}
              {side.items.length === 0 && <li className="px-2 py-3 text-muted">Nothing here yet</li>}
            </ul>
          </section>
          {selected && (selected.x + selected.w < 0 || selected.y + heightOf(selected) < 0 || selected.x > design.width || selected.y > design.height) && (
            <Notice tone="warning">This item is outside the page, so it won't be printed.</Notice>
          )}
        </aside>
      </div>
    </div>
  );
}

function OtherColumn({ onAdd }: { onAdd: (tag: string) => void }) {
  const [label, setLabel] = useState("");
  const tag = toTag(label);
  return (
    <form
      className="col-span-full mt-1 flex max-w-60 gap-1 px-2.5"
      onSubmit={(event) => {
        event.preventDefault();
        if (tag) onAdd(tag);
        setLabel("");
      }}
    >
      <input aria-label="Another spreadsheet column" placeholder="Other column" maxLength={40} className={`${inputClass} w-full min-w-0`} value={label} onChange={(event) => setLabel(event.target.value)} />
      <Button type="submit" disabled={!tag}>
        Add
      </Button>
    </form>
  );
}
