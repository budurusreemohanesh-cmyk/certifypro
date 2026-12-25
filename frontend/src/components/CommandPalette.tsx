import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Award, IdCard, LayoutTemplate, Plus, ScanLine, Search, Settings, User, type LucideIcon } from "lucide-react";
import { listBatches, listTemplates, searchPeople, type Person } from "../api";
import { useLoad } from "../util";

interface Entry {
  key: string;
  group: string;
  title: string;
  note?: string;
  icon: LucideIcon;
  to: string;
}

const ACTIONS: Entry[] = [
  { key: "new-batch", group: "Go to", title: "New batch", icon: Plus, to: "/batches/new" },
  { key: "new-design", group: "Go to", title: "New design", icon: LayoutTemplate, to: "/templates/new" },
  { key: "check-in", group: "Go to", title: "Check-in", icon: ScanLine, to: "/check-in" },
  { key: "settings", group: "Go to", title: "Settings", icon: Settings, to: "/settings" },
];

/** Finds any person, batch, design or page from the keyboard. */
export default function CommandPalette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const listId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [text, setText] = useState("");
  const [people, setPeople] = useState<Person[]>([]);
  const [at, setAt] = useState(0);
  const { data: batches } = useLoad(listBatches, []);
  const { data: designs } = useLoad(listTemplates, []);
  const wanted = text.trim().toLowerCase();

  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  useEffect(() => {
    if (wanted.length < 2) {
      setPeople([]);
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      searchPeople(wanted)
        .then((found) => current && setPeople(found))
        .catch(() => current && setPeople([]));
    }, 180);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [wanted]);

  const entries = useMemo(() => {
    const matches = (title: string) => title.toLowerCase().includes(wanted);
    return [
      ...people.map((person): Entry => ({
        key: `${person.kind}-${person.id}`,
        group: "People",
        title: person.name,
        note: `${person.id}, ${person.event_name}`,
        icon: User,
        to: `/batches/${person.kind}/${person.batch_id}?find=${encodeURIComponent(person.id)}`,
      })),
      ...(batches ?? [])
        .filter((batch) => matches(batch.event_name))
        .slice(0, wanted ? 6 : 4)
        .map((batch): Entry => ({
          key: batch.id,
          group: wanted ? "Batches" : "Recent batches",
          title: batch.event_name,
          note: batch.kind === "id-card" ? "ID cards" : "Certificates",
          icon: batch.kind === "id-card" ? IdCard : Award,
          to: `/batches/${batch.kind}/${batch.id}`,
        })),
      ...(wanted ? (designs ?? []) : [])
        .filter((design) => matches(design.name))
        .slice(0, 4)
        .map((design): Entry => ({
          key: design.id,
          group: "Start a batch with",
          title: design.name,
          icon: LayoutTemplate,
          to: `/batches/new?kind=${design.kind}&design=${design.id}`,
        })),
      ...ACTIONS.filter((action) => matches(action.title)),
    ];
  }, [people, batches, designs, wanted]);
  const chosen = Math.min(at, entries.length - 1);

  const open = (entry?: Entry) => {
    if (!entry) return;
    onClose();
    navigate(entry.to);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = (chosen + (event.key === "ArrowDown" ? 1 : -1) + entries.length) % Math.max(entries.length, 1);
      setAt(next);
      document.getElementById(`${listId}-${next}`)?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter") {
      event.preventDefault();
      open(entries[chosen]);
    }
  };

  return (
    <dialog
      ref={dialog}
      aria-label="Search"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onPointerDown={(event) => event.target === dialog.current && onClose()}
      className="mx-auto mb-auto mt-[12vh] w-[min(38rem,calc(100vw-2rem))] overflow-hidden rounded-2xl p-0 shadow-2xl"
    >
      <div className="flex items-center gap-3 border-b border-line px-4">
        <Search className="size-5 shrink-0 text-field" aria-hidden />
        <input
          autoFocus
          role="combobox"
          aria-expanded
          aria-controls={listId}
          aria-activedescendant={entries.length ? `${listId}-${chosen}` : undefined}
          aria-label="Search people, batches and designs"
          placeholder="Search people, batches and designs"
          className="h-14 w-full text-base outline-none placeholder:text-field"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setAt(0);
          }}
          onKeyDown={onKeyDown}
        />
        <button type="button" onClick={onClose} className="rounded border border-line px-1.5 py-0.5 text-xs text-muted hover:bg-panel">
          Esc
        </button>
      </div>
      <ul id={listId} role="listbox" aria-label="Results" className="max-h-[52vh] overflow-y-auto p-2">
        {entries.map((entry, index) => {
          const Icon = entry.icon;
          return (
            <li key={entry.key} role="presentation">
              {entry.group !== entries[index - 1]?.group && (
                <p role="presentation" className="px-3 pb-1 pt-3 text-xs font-medium text-muted">
                  {entry.group}
                </p>
              )}
              {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events */}
              <div
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === chosen}
                onPointerMove={() => setAt(index)}
                onClick={() => open(entry)}
                className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 ${index === chosen ? "bg-accent-soft" : ""}`}
              >
                <Icon className={`size-4 shrink-0 ${index === chosen ? "text-accent" : "text-field"}`} aria-hidden />
                <span className="min-w-0 flex-1 truncate font-medium">{entry.title}</span>
                {entry.note && <span className="max-w-[45%] truncate text-xs text-muted">{entry.note}</span>}
              </div>
            </li>
          );
        })}
        {entries.length === 0 && <li className="px-3 py-10 text-center text-muted">Nothing found for "{text.trim()}"</li>}
      </ul>
    </dialog>
  );
}
