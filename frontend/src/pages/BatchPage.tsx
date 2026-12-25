import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ChevronDown, Download, Eye, Link2, Mail, Search } from "lucide-react";
import {
  batchDownloadPath,
  deleteBatch,
  downloadFile,
  generateBatch,
  getBatch,
  getProgress,
  getSettings,
  KIND_LABEL,
  previewRecord,
  recordDownloadPath,
  replaceCardPhoto,
  type BatchDetail,
  type BatchDownload,
  type IssuedRecord,
  type Kind,
  type RecordStatus,
} from "../api";
import DesignPreview from "../components/DesignPreview";
import Dialog from "../components/Dialog";
import EmailDialog from "../components/EmailDialog";
import { shrinkPhoto } from "../components/PhotosStep";
import { Button, buttonClass, DesignThumb, inputClass, Loading, LoadError, Notice, PageHeader, Panel, StatusBadge } from "../components/ui";
import { countOf, formatDate, formatNumber, useLoad } from "../util";

const PAGE_SIZE = 25;

export default function BatchPage() {
  const params = useParams();
  const kind: Kind = params.kind === "certificate" ? "certificate" : "id-card";
  const id = params.batchId!;
  const label = KIND_LABEL[kind];

  const [address] = useSearchParams();
  const found = address.get("find") ?? "";
  const [searchText, setSearchText] = useState(found);
  const [query, setQuery] = useState<{ search: string; status: RecordStatus | ""; page: number }>({
    search: found,
    status: "",
    page: 0,
  });
  const { data: batch, error, reload } = useLoad(
    () => getBatch(kind, id, { search: query.search, status: query.status, limit: PAGE_SIZE, offset: query.page * PAGE_SIZE }),
    [kind, id, query],
  );
  const [progress, setProgress] = useState<{ completed_rows: number; failed_rows: number }>();
  const [problem, setProblem] = useState("");
  const [starting, setStarting] = useState(false);
  const [preview, setPreview] = useState<IssuedRecord>();
  const [emailing, setEmailing] = useState(false);

  // Wait for a pause in typing before searching
  useEffect(() => {
    const timer = setTimeout(
      () => setQuery((current) => (current.search === searchText.trim() ? current : { ...current, search: searchText.trim(), page: 0 })),
      300,
    );
    return () => clearTimeout(timer);
  }, [searchText]);

  const generating = batch?.status === "generating";
  useEffect(() => {
    if (!generating) return;
    let stopped = false;
    let timer: number;
    const check = async () => {
      try {
        const next = await getProgress(kind, id);
        if (stopped) return;
        setProgress(next);
        if (next.status !== "generating") {
          await reload();
          return;
        }
      } catch {
        // A single missed check is fine, the next one will catch up
      }
      if (!stopped) timer = window.setTimeout(check, 1200);
    };
    void check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [generating, kind, id, reload]);

  // Follow emails as they go out
  const sending = (batch?.email.queued ?? 0) > 0;
  useEffect(() => {
    if (!sending) return;
    const timer = setInterval(reload, 2000);
    return () => clearInterval(timer);
  }, [sending, reload]);

  const generate = async () => {
    setStarting(true);
    setProblem("");
    try {
      await generateBatch(kind, id);
      setProgress(undefined);
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const back = { to: "/batches", label: "Batches" };
  if (!batch) {
    return (
      <>
        <PageHeader title="Batch" back={back} />
        {error ? <LoadError message={error} retry={reload} /> : <Loading label="Loading batch" />}
      </>
    );
  }

  const isDraft = batch.status === "draft" || batch.status === "validating";
  const needsRefresh = batch.missing_files > 0 || batch.outdated_links > 0;
  const setupLink = `/batches/${kind}/${id}/setup`;

  return (
    <>
      <PageHeader
        title={batch.event_name}
        back={back}
        description={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <StatusBadge status={batch.status} />
            {batch.template_name && <span>{batch.template_name}</span>}
            <span>Created {formatDate(batch.created_at)}</span>
          </span>
        }
        actions={
          batch.completed_rows > 0 && !generating ? (
            <>
              <Button disabled={batch.missing_files > 0 || sending} onClick={() => setEmailing(true)}>
                <Mail className="size-4" aria-hidden />
                Email
              </Button>
              <DownloadMenu kind={kind} id={id} disabled={batch.missing_files > 0} onError={setProblem} />
            </>
          ) : undefined
        }
      />

      {!isDraft && !generating && <Figures batch={batch} />}

      <div className="mb-6 space-y-3 empty:hidden">
        {problem && <Notice tone="error">{problem}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        {generating && <Progress batch={batch} progress={progress} />}
        {sending && (
          <Notice title={`Sending emails, ${formatNumber(batch.email.queued)} to go`}>You can leave this page. Sending continues on the server.</Notice>
        )}
        {!sending && batch.email.sent > 0 && batch.email.failed === 0 && (
          <Notice tone="success">{countOf(batch.email.sent, "person has", "people have")} been emailed their {label.one}.</Notice>
        )}
        {!sending && batch.email.failed > 0 && (
          <Notice tone="warning" title={`${countOf(batch.email.failed, "email")} couldn't be sent`} action={<Button onClick={() => setEmailing(true)}>Try those again</Button>}>
            {formatNumber(batch.email.sent)} sent. The reason is shown under each name.
          </Notice>
        )}
        {isDraft && (
          <Notice
            title="This batch isn't finished"
            action={
              <Link to={setupLink} className={buttonClass("primary")}>
                Continue setup
              </Link>
            }
          >
            Your spreadsheet is saved. Match its columns to the design, then create the {label.many}.
          </Notice>
        )}
        {batch.status === "failed" && (
          <Notice
            tone="error"
            title={`The ${label.many} couldn't be created`}
            action={
              <div className="flex flex-wrap gap-2">
                {batch.completed_rows === 0 && (
                  <Link to={setupLink} className={buttonClass()}>
                    Check setup
                  </Link>
                )}
                <Button variant="primary" busy={starting} onClick={generate}>
                  Try again
                </Button>
              </div>
            }
          >
            Generation stopped before it finished. Nothing that was already created is lost.
          </Notice>
        )}
        {batch.status === "completed" && batch.failed_rows > 0 && (
          <Notice
            tone="warning"
            title={`${countOf(batch.failed_rows, label.one)} couldn't be created`}
            action={
              <Button busy={starting} onClick={generate}>
                Try those again
              </Button>
            }
          >
            Filter the list by Failed to see why.
          </Notice>
        )}
        {batch.status === "completed" && needsRefresh && (
          <Notice
            tone="warning"
            title={
              batch.missing_files > 0
                ? `Files are missing for ${countOf(batch.missing_files, label.one)}`
                : `${countOf(batch.outdated_links, label.one)} still ${batch.outdated_links === 1 ? "uses" : "use"} the old web address`
            }
            action={
              <Button variant="primary" busy={starting} onClick={generate}>
                {batch.missing_files > 0 ? "Restore files" : `Update ${label.many}`}
              </Button>
            }
          >
            {batch.missing_files > 0
              ? "They were deleted from storage. Restoring draws them again with the same IDs."
              : "Their link won't open the right page. Updating keeps the same IDs, but printed copies need reprinting."}
          </Notice>
        )}
      </div>

      {!isDraft && (batch.records_total > 0 || query.search || query.status) && (
        <section aria-label={label.many}>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <div className="relative w-full sm:w-72">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-field" aria-hidden />
              <input
                type="search"
                aria-label="Search people"
                placeholder={kind === "id-card" ? "Search name, ID, team or college" : "Search name or ID"}
                className={`${inputClass} w-full pl-8`}
                value={searchText}
                onChange={(event) => setSearchText(event.target.value)}
              />
            </div>
            <select
              aria-label="Status"
              className={inputClass}
              value={query.status}
              onChange={(event) => setQuery({ ...query, status: event.target.value as RecordStatus | "", page: 0 })}
            >
              <option value="">All statuses</option>
              <option value="generated">Ready</option>
              <option value="failed">Failed</option>
            </select>
          </div>
          <Panel>
            <Records batch={batch} onPreview={setPreview} onError={setProblem} />
          </Panel>
          <Pagination
            page={query.page}
            total={batch.records_total}
            onChange={(page) => setQuery({ ...query, page })}
          />
        </section>
      )}

      {!generating && !sending && <DeleteBatch batch={batch} />}
      {preview && (
        <PreviewDialog kind={kind} record={preview} usesPhotos={batch.uses_photos ?? false} onChanged={reload} onClose={() => setPreview(undefined)} />
      )}
      {emailing && (
        <EmailDialog
          batch={batch}
          onClose={() => setEmailing(false)}
          onSent={() => {
            setEmailing(false);
            void reload();
          }}
        />
      )}
    </>
  );
}

/** What has happened with this batch so far. */
function Figures({ batch }: { batch: BatchDetail }) {
  const figures: { label: string; value: number; of?: number; to?: string }[] = [
    { label: "Created", value: batch.completed_rows, of: batch.total_rows },
    { label: "Emailed", value: batch.email.sent, of: batch.completed_rows },
  ];
  if (batch.kind === "id-card") {
    figures.push({ label: "Checked in", value: batch.present ?? 0, of: batch.completed_rows, to: batch.completed_rows ? `/check-in/${batch.id}` : undefined });
  }
  return (
    <div className="mb-6 flex overflow-hidden rounded-xl border border-line bg-white">
      <DesignThumb kind={batch.kind} id={batch.template_id} className="w-28 border-r border-line p-3 max-sm:hidden" />
      <dl className="grid flex-1 grid-cols-3 divide-x divide-line">
        {figures.map(({ label, value, of, to }) => (
          <div key={label} className={`relative flex flex-col justify-center px-4 py-5 sm:px-8 ${to ? "hover:bg-panel" : ""}`}>
            <dt className="text-xs text-muted">
              {to ? (
                <Link to={to} className="font-medium text-accent after:absolute after:inset-0">
                  {label}
                </Link>
              ) : (
                label
              )}
            </dt>
            <dd className="mt-1 tabular-nums">
              <span className="font-display text-2xl font-bold sm:text-3xl">{formatNumber(value)}</span>
              {of !== undefined && <span className="ml-1.5 text-muted max-sm:block max-sm:ml-0">of {formatNumber(of)}</span>}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Progress({ batch, progress }: { batch: BatchDetail; progress?: { completed_rows: number; failed_rows: number } }) {
  const done = progress ? progress.completed_rows + progress.failed_rows : batch.completed_rows;
  const percent = batch.total_rows ? Math.min(100, Math.round((done / batch.total_rows) * 100)) : 0;
  return (
    <div className="rounded-xl border border-line bg-white p-5">
      <div className="mb-2 flex justify-between gap-4">
        <p className="font-medium">Creating {KIND_LABEL[batch.kind].many}</p>
        <p className="tabular-nums text-muted">
          {formatNumber(done)} of {formatNumber(batch.total_rows)}
        </p>
      </div>
      <div
        role="progressbar"
        aria-label={`Creating ${KIND_LABEL[batch.kind].many}`}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 overflow-hidden rounded-full bg-panel ring-1 ring-line"
      >
        <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${percent}%` }} />
      </div>
      <p className="mt-2 text-xs text-muted">You can leave this page. The work continues on the server.</p>
    </div>
  );
}

function DownloadMenu({
  kind,
  id,
  disabled,
  onError,
}: {
  kind: Kind;
  id: string;
  disabled: boolean;
  onError: (message: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  const download = async (type: BatchDownload) => {
    setOpen(false);
    setBusy(true);
    onError("");
    try {
      await downloadFile(batchDownloadPath(kind, id, type));
    } catch (failure) {
      onError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (kind === "certificate") {
    return (
      <Button variant="primary" busy={busy} disabled={disabled} onClick={() => download("download-zip")}>
        {!busy && <Download className="size-4" aria-hidden />}
        {busy ? "Preparing" : "Download all"}
      </Button>
    );
  }

  const options: { type: BatchDownload; title: string; note: string }[] = [
    { type: "download-pdf", title: "One PDF", note: "Every card, front and back" },
    { type: "download-sheet", title: "A4 print sheets", note: "Four card fronts on each page" },
    { type: "download-zip", title: "ZIP of separate files", note: "A PDF and two images per person" },
  ];
  return (
    <div
      ref={box}
      className="relative"
      onBlur={(event) => !box.current?.contains(event.relatedTarget) && setOpen(false)}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          setOpen(false);
          box.current?.querySelector("button")?.focus();
        }
      }}
    >
      <Button variant="primary" busy={busy} disabled={disabled} aria-expanded={open} onClick={() => setOpen(!open)}>
        {!busy && <Download className="size-4" aria-hidden />}
        {busy ? "Preparing" : "Download"}
        <ChevronDown className="size-4" aria-hidden />
      </Button>
      {open && (
        <ul className="absolute left-0 top-full z-10 mt-1 w-64 rounded-lg border border-line bg-white p-1 shadow-lg sm:left-auto sm:right-0">
          {options.map((option) => (
            <li key={option.type}>
              <button type="button" className="w-full rounded-md px-3 py-2 text-left hover:bg-panel" onClick={() => download(option.type)}>
                <span className="block font-medium">{option.title}</span>
                <span className="block text-xs text-muted">{option.note}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const iconButton =
  "grid size-9 place-items-center rounded-md text-muted hover:bg-accent-soft hover:text-accent disabled:cursor-not-allowed disabled:opacity-40";

function Records({
  batch,
  onPreview,
  onError,
}: {
  batch: BatchDetail;
  onPreview: (record: IssuedRecord) => void;
  onError: (message: string) => void;
}) {
  const [copied, setCopied] = useState("");
  const { data: settings } = useLoad(getSettings, []);

  const copyLink = async (record: IssuedRecord) => {
    const base = settings?.public_app_url ?? window.location.origin;
    try {
      await navigator.clipboard.writeText(`${base}/verify/${encodeURIComponent(record.publicId)}`);
      setCopied(record.id);
      setTimeout(() => setCopied(""), 1500);
    } catch {
      onError("Your browser blocked copying the link.");
    }
  };

  if (batch.records.length === 0) {
    return <p className="px-5 py-14 text-center text-muted">No one matches. Try a different name, ID or status.</p>;
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead className="border-b border-line bg-panel/60 text-xs text-muted">
        <tr>
          <th className="px-4 py-3 font-medium sm:px-5">Name</th>
          <th className="hidden px-4 py-3 font-medium sm:table-cell">ID</th>
          <th className="hidden px-4 py-3 font-medium sm:table-cell">Status</th>
          <th className="px-4 py-3 text-right font-medium sm:px-5">Actions</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-line">
        {batch.records.map((record) => (
          <tr key={record.id} className="hover:bg-panel">
            <td className="px-4 py-3 sm:px-5">
              <p className="font-medium">{record.title}</p>
              <p className="text-xs text-muted sm:hidden">{record.publicId}</p>
              {record.detail && <p className="text-xs text-muted">{record.detail}</p>}
              {record.error && <p className="text-xs text-bad">{record.error}</p>}
              {batch.uses_photos && record.hasPhoto === false && <p className="text-xs text-warn">No photo</p>}
              {record.emailStatus === "sent" && <p className="text-xs text-ok">Emailed to {record.email}</p>}
              {record.emailStatus === "failed" && <p className="text-xs text-bad">Not emailed: {record.emailError}</p>}
            </td>
            <td className="hidden px-4 py-3 tabular-nums text-muted sm:table-cell lg:whitespace-nowrap">{record.publicId}</td>
            <td className="hidden px-4 py-3 sm:table-cell">
              <StatusBadge status={record.status} />
            </td>
            <td className="px-2 py-1.5 sm:px-3">
              <div className="flex items-center justify-end">
                {copied === record.id && (
                  <span role="status" className="mr-1 text-xs text-ok">
                    Link copied
                  </span>
                )}
                {record.status === "generated" && (
                  <>
                    <button type="button" className={iconButton} title="Preview" aria-label={`Preview ${record.title}`} onClick={() => onPreview(record)}>
                      <Eye className="size-4" aria-hidden />
                    </button>
                    <button
                      type="button"
                      className={iconButton}
                      title="Copy verification link"
                      aria-label={`Copy verification link for ${record.title}`}
                      onClick={() => copyLink(record)}
                    >
                      <Link2 className="size-4" aria-hidden />
                    </button>
                    <button
                      type="button"
                      className={iconButton}
                      title="Download PDF"
                      aria-label={`Download PDF for ${record.title}`}
                      onClick={() => downloadFile(recordDownloadPath(batch.kind, record.id)).catch((failure) => onError(failure.message))}
                    >
                      <Download className="size-4" aria-hidden />
                    </button>
                  </>
                )}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Pagination({ page, total, onChange }: { page: number; total: number; onChange: (page: number) => void }) {
  if (total === 0) return null;
  const last = Math.ceil(total / PAGE_SIZE) - 1;
  return (
    <div className="mt-3 flex items-center justify-between gap-4 text-muted">
      <p className="tabular-nums">
        {page * PAGE_SIZE + 1} to {Math.min(total, (page + 1) * PAGE_SIZE)} of {formatNumber(total)}
      </p>
      {last > 0 && (
        <div className="flex gap-2">
          <Button disabled={page === 0} onClick={() => onChange(page - 1)}>
            Previous
          </Button>
          <Button disabled={page >= last} onClick={() => onChange(page + 1)}>
            Next
          </Button>
        </div>
      )}
    </div>
  );
}

function PreviewDialog({
  kind,
  record,
  usesPhotos,
  onChanged,
  onClose,
}: {
  kind: Kind;
  record: IssuedRecord;
  usesPhotos: boolean;
  onChanged: () => void;
  onClose: () => void;
}) {
  const { data, error, reload } = useLoad(() => previewRecord(kind, record.id), [kind, record.id]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  const changePhoto = async (file?: File) => {
    if (!file) return;
    setBusy(true);
    setProblem("");
    try {
      await replaceCardPhoto(record.id, await shrinkPhoto(file));
      await reload();
      onChanged();
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title={record.title} subtitle={record.publicId} onClose={onClose}>
      {error ? <LoadError message={error} retry={reload} /> : data ? <DesignPreview preview={data} name={record.title} /> : <Loading label="Drawing preview" />}
      {problem && (
        <Notice tone="error" className="mt-4">
          {problem}
        </Notice>
      )}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        {usesPhotos && (
          <label className={`${buttonClass()} mr-auto focus-within:outline-2 focus-within:outline-accent`}>
            {busy ? "Drawing the card" : "Change photo"}
            <input
              type="file"
              accept="image/*"
              className="sr-only"
              disabled={busy}
              onChange={(event) => {
                void changePhoto(event.target.files?.[0]);
                event.target.value = "";
              }}
            />
          </label>
        )}
        <a href={`/verify/${encodeURIComponent(record.publicId)}`} target="_blank" rel="noreferrer" className={buttonClass()}>
          Open verification page
        </a>
        <Button variant="primary" onClick={onClose}>
          Close
        </Button>
      </div>
    </Dialog>
  );
}

function DeleteBatch({ batch }: { batch: BatchDetail }) {
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const many = KIND_LABEL[batch.kind].many;
  const issued = batch.completed_rows > 0;

  const remove = async () => {
    setBusy(true);
    try {
      await deleteBatch(batch.kind, batch.id);
      navigate("/batches", { replace: true });
    } catch (failure) {
      setProblem((failure as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="mt-12 border-t border-line pt-5">
      <Button className="text-bad" onClick={() => setAsking(true)}>
        Delete batch
      </Button>
      {asking && (
        <Dialog title={`Delete ${batch.event_name}?`} onClose={() => setAsking(false)}>
          <p>
            This deletes the spreadsheet{issued && `, ${countOf(batch.completed_rows, KIND_LABEL[batch.kind].one)} and their files`}. It can't be undone.
          </p>
          {issued && <p className="mt-2">Anyone who scans one of these {many} will see that no record exists.</p>}
          {problem && (
            <Notice tone="error" className="mt-4">
              {problem}
            </Notice>
          )}
          <div className="mt-5 flex justify-end gap-2">
            <Button onClick={() => setAsking(false)}>Keep it</Button>
            <Button className="border-bad text-bad" busy={busy} onClick={remove}>
              Delete batch
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
