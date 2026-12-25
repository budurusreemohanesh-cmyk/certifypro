import { useId, useState } from "react";
import { FileText, Upload, X } from "lucide-react";

const MAX_MB = 50;

/** File picker that also accepts drag and drop. The input stays focusable for keyboard users. */
export default function UploadZone({
  label,
  hint,
  extensions,
  file,
  onChange,
}: {
  label: string;
  hint?: string;
  extensions: string[];
  file: File | null;
  onChange: (file: File | null) => void;
}) {
  const id = useId();
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");

  const choose = (next?: File) => {
    if (!next) return;
    if (!extensions.some((extension) => next.name.toLowerCase().endsWith(extension))) {
      setError(`${next.name} can't be used here. Choose a ${extensions.join(" or ")} file.`);
    } else if (next.size > MAX_MB * 1024 * 1024) {
      setError(`${next.name} is larger than ${MAX_MB} MB.`);
    } else {
      setError("");
      onChange(next);
    }
  };

  return (
    <div>
      <p id={`${id}-label`} className="mb-1 font-medium">
        {label}
      </p>
      {file ? (
        <div className="flex items-center gap-3 rounded-md border border-line bg-white px-3 py-2.5">
          <FileText className="size-5 shrink-0 text-accent" aria-hidden />
          <span className="min-w-0 flex-1 truncate">{file.name}</span>
          <span className="text-xs text-muted">{Math.max(1, Math.round(file.size / 1024))} KB</span>
          <button
            type="button"
            className="grid size-8 place-items-center rounded-md text-muted hover:bg-panel hover:text-ink"
            aria-label={`Remove ${file.name}`}
            onClick={() => onChange(null)}
          >
            <X className="size-4" aria-hidden />
          </button>
        </div>
      ) : (
        <label
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            choose(event.dataTransfer.files[0]);
          }}
          className={`flex flex-col items-center gap-1 rounded-md border border-dashed px-4 py-7 text-center transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent ${
            dragging ? "border-accent bg-accent-soft" : "border-field bg-white hover:border-accent"
          }`}
        >
          <Upload className="mb-1 size-5 text-accent" aria-hidden />
          <span>
            <span className="font-medium text-accent">Choose a file</span> or drop it here
          </span>
          {hint && <span className="text-xs text-muted">{hint}</span>}
          <input
            type="file"
            className="sr-only"
            accept={extensions.join(",")}
            aria-labelledby={`${id}-label`}
            aria-describedby={error ? `${id}-error` : undefined}
            onChange={(event) => choose(event.target.files?.[0])}
          />
        </label>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1 text-xs text-bad">
          {error}
        </p>
      )}
    </div>
  );
}
