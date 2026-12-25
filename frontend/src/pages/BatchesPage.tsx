import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { listBatches, type BatchSummary, type Kind } from "../api";
import { buttonClass, DesignThumb, EmptyState, inputClass, LoadError, PageHeader, Panel, Skeleton, StatusBadge } from "../components/ui";
import { formatDate, formatNumber, useLoad } from "../util";

const FILTERS = [
  { value: "all", label: "All", match: () => true },
  { value: "draft", label: "Drafts", match: (b: BatchSummary) => b.status === "draft" || b.status === "validating" },
  { value: "completed", label: "Completed", match: (b: BatchSummary) => b.status === "completed" },
  { value: "failed", label: "Failed", match: (b: BatchSummary) => b.status === "failed" },
];

export default function BatchesPage() {
  const { data: batches, error, loading, reload } = useLoad(listBatches, []);
  const generating = batches?.some((batch) => batch.status === "generating");
  useEffect(() => {
    if (!generating) return;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [generating, reload]);

  const [filter, setFilter] = useState("all");
  const [kind, setKind] = useState<Kind | "">("");
  const [search, setSearch] = useState("");

  const matching = useMemo(
    () =>
      (batches ?? []).filter(
        (batch) => (!kind || batch.kind === kind) && batch.event_name.toLowerCase().includes(search.trim().toLowerCase()),
      ),
    [batches, kind, search],
  );
  const shown = matching.filter(FILTERS.find((option) => option.value === filter)!.match);

  const newBatch = (
    <Link to="/batches/new" className={buttonClass("primary")}>
      <Plus className="size-4" aria-hidden />
      New batch
    </Link>
  );

  return (
    <>
      <PageHeader
        title="Batches"
        description="Each batch turns one spreadsheet of people into ID cards or certificates."
        // Wide screens always have this button at the top
        actions={batches?.length ? <div className="lg:hidden">{newBatch}</div> : undefined}
      />
      {error ? (
        <LoadError message={error} retry={reload} />
      ) : !batches && loading ? (
        <Panel>
          <Skeleton label="Loading batches" />
        </Panel>
      ) : !batches?.length ? (
        <EmptyState title="Create your first batch" action={newBatch}>
          Pick a design, upload a spreadsheet of people, and get print-ready files for everyone.
        </EmptyState>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-1">
              {FILTERS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={filter === option.value}
                  onClick={() => setFilter(option.value)}
                  className={`min-h-9 rounded-md px-3 font-medium ${filter === option.value ? "bg-navy text-white" : "text-muted hover:bg-white hover:text-ink"}`}
                >
                  {option.label} <span className="font-normal tabular-nums">{matching.filter(option.match).length}</span>
                </button>
              ))}
            </div>
            <div className="flex w-full gap-2 sm:ml-auto sm:w-auto">
              <select aria-label="Type" className={inputClass} value={kind} onChange={(event) => setKind(event.target.value as Kind | "")}>
                <option value="">All types</option>
                <option value="id-card">ID cards</option>
                <option value="certificate">Certificates</option>
              </select>
              <div className="relative flex-1 sm:w-60">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-field" aria-hidden />
                <input
                  type="search"
                  aria-label="Search batches"
                  placeholder="Search by event name"
                  className={`${inputClass} w-full pl-8`}
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </div>
            </div>
          </div>

          {shown.length === 0 ? (
            <EmptyState title="No batches match">Try another status, type or event name.</EmptyState>
          ) : (
            <Panel>
              <table className="w-full border-collapse text-left">
                <thead className="border-b border-line bg-panel/60 text-xs text-muted">
                  <tr>
                    <th className="px-4 py-3 font-medium sm:px-5">Event</th>
                    <th className="hidden px-4 py-3 font-medium md:table-cell">Type</th>
                    <th className="hidden w-56 px-4 py-3 font-medium sm:table-cell">Progress</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="hidden px-5 py-3 text-right font-medium lg:table-cell">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {shown.map((batch) => (
                    <tr key={batch.id} className="relative hover:bg-panel">
                      <td className="px-4 py-3 sm:px-5">
                        <div className="flex items-center gap-4">
                          <DesignThumb kind={batch.kind} id={batch.template_id} className="h-14 w-11 rounded-md ring-1 ring-line max-sm:hidden" />
                          <div className="min-w-0">
                            {/* The link covers the whole row */}
                            <Link to={`/batches/${batch.kind}/${batch.id}`} className="font-medium after:absolute after:inset-0">
                              {batch.event_name}
                            </Link>
                            <p className="text-xs text-muted">
                              <span className="md:hidden">
                                {batch.kind === "id-card" ? "ID cards" : "Certificates"}, {formatDate(batch.created_at)}
                              </span>
                              <span className="hidden md:inline">{batch.template_name}</span>
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="hidden whitespace-nowrap px-4 py-3 md:table-cell">{batch.kind === "id-card" ? "ID cards" : "Certificates"}</td>
                      <td className="hidden px-4 py-3 sm:table-cell">
                        <div className="flex items-center gap-3 whitespace-nowrap tabular-nums">
                          <span aria-hidden className="h-1.5 w-20 overflow-hidden rounded-full bg-line">
                            <span
                              className={`block h-full rounded-full ${batch.status === "failed" ? "bg-bad" : "bg-accent"}`}
                              style={{ width: `${batch.total_rows ? (batch.completed_rows / batch.total_rows) * 100 : 0}%` }}
                            />
                          </span>
                          {formatNumber(batch.completed_rows)} of {formatNumber(batch.total_rows)}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={batch.status} />
                      </td>
                      <td className="hidden whitespace-nowrap px-5 py-3 text-right text-muted lg:table-cell">{formatDate(batch.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          )}
        </>
      )}
    </>
  );
}
