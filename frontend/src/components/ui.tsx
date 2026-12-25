import { useEffect, useId, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ChevronLeft, Info, LoaderCircle } from "lucide-react";
import type { BatchStatus, RecordStatus } from "../api";

type Variant = "primary" | "secondary" | "quiet";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-white hover:bg-accent-strong",
  secondary: "border border-line bg-white hover:bg-panel",
  quiet: "text-accent hover:bg-accent-soft",
};

export const buttonClass = (variant: Variant = "secondary") =>
  `inline-flex min-h-9 items-center justify-center gap-2 whitespace-nowrap rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]}`;

export function Button({
  variant,
  busy = false,
  className = "",
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <button type="button" className={`${buttonClass(variant)} ${className}`} disabled={disabled || busy} {...rest}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function PageHeader({
  title,
  description,
  back,
  actions,
}: {
  title: string;
  description?: ReactNode;
  back?: { to: string; label: string };
  actions?: ReactNode;
}) {
  return (
    <header className="mb-6">
      <title>{`${title} | CertifyPro`}</title>
      {back && (
        <Link to={back.to} className="mb-3 inline-flex items-center gap-1 text-muted hover:text-ink">
          <ChevronLeft className="size-4" aria-hidden />
          {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 max-w-3xl flex-1 basis-72">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {description && <div className="mt-1 text-muted">{description}</div>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  );
}

const TONES = {
  info: { box: "bg-accent-soft", icon: <Info className="text-accent" aria-hidden /> },
  success: { box: "bg-ok-soft", icon: <CheckCircle2 className="text-ok" aria-hidden /> },
  warning: { box: "bg-warn-soft", icon: <AlertTriangle className="text-warn" aria-hidden /> },
  error: { box: "bg-bad-soft", icon: <AlertTriangle className="text-bad" aria-hidden /> },
};

export function Notice({
  tone = "info",
  title,
  children,
  action,
  className = "",
}: {
  tone?: keyof typeof TONES;
  title?: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex flex-wrap items-center gap-x-4 gap-y-3 rounded-lg px-4 py-3 ${TONES[tone].box} ${className}`}
    >
      <div className="flex min-w-0 flex-1 basis-64 gap-3 [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0">
        {TONES[tone].icon}
        <div className="min-w-0">
          {title && <p className="font-medium">{title}</p>}
          {children && <div className={title ? "text-muted" : ""}>{children}</div>}
        </div>
      </div>
      {action}
    </div>
  );
}

const STATUS: Record<BatchStatus | RecordStatus, { label: string; tone: string }> = {
  draft: { label: "Draft", tone: "bg-panel text-muted" },
  validating: { label: "Draft", tone: "bg-panel text-muted" },
  generating: { label: "Generating", tone: "bg-accent-soft text-accent-strong" },
  completed: { label: "Completed", tone: "bg-ok-soft text-ok" },
  failed: { label: "Failed", tone: "bg-bad-soft text-bad" },
  pending: { label: "Waiting", tone: "bg-panel text-muted" },
  generated: { label: "Ready", tone: "bg-ok-soft text-ok" },
};

export function StatusBadge({ status }: { status: BatchStatus | RecordStatus }) {
  return (
    <span className={`inline-block whitespace-nowrap rounded px-2 py-0.5 text-xs font-medium ${STATUS[status].tone}`}>
      {STATUS[status].label}
    </span>
  );
}

export const inputClass =
  "min-h-9 rounded-md border border-field/60 bg-white px-3 py-1.5 text-sm placeholder:text-field hover:border-field disabled:bg-panel";

export function TextField({
  label,
  hint,
  error,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: ReactNode; error?: string }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-medium">
        {label}
      </label>
      <input
        id={id}
        className={`${inputClass} w-full ${error ? "border-bad" : ""}`}
        aria-invalid={error ? true : undefined}
        aria-describedby={hint || error ? `${id}-note` : undefined}
        {...rest}
      />
      {(error || hint) && (
        <p id={`${id}-note`} className={`mt-1 text-xs ${error ? "text-bad" : "text-muted"}`}>
          {error || hint}
        </p>
      )}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="flex items-center justify-center gap-2 py-20 text-muted">
      <LoaderCircle className="size-4 animate-spin" aria-hidden />
      {label}
    </p>
  );
}

export function LoadError({ message, retry }: { message: string; retry: () => void }) {
  return (
    <Notice tone="error" title="This page couldn't load" action={<Button onClick={retry}>Try again</Button>}>
      {message}
    </Notice>
  );
}

export function EmptyState({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-field/50 px-6 py-14 text-center">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mx-auto mt-1 max-w-md text-muted">{children}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

/** Shows an uploaded design as an image, so nothing inside the file can run in the page. */
export function SvgImage({ svg, alt, className = "" }: { svg: string; alt: string; className?: string }) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    const next = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [svg]);
  return url ? <img src={url} alt={alt} className={className} /> : null;
}
