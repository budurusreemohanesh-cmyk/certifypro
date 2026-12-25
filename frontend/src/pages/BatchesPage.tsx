import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { KIND_LABEL, listBatches, type BatchSummary, type Kind } from "../api";
import { buttonClass, EmptyState, inputClass, Loading, LoadError, PageHeader, StatusBadge } from "../components/ui";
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
        actions={batches?.length ? newBatch : undefined}
      />
      {error ? (
        <LoadError message={error} retry={reload} />
      ) : !batches && loading ? (
        <Loading label="Loading batches" />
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
                  className={`min-h-9 rounded-md px-3 font-medium ${filter === option.value ? "bg-accent-soft text-accent-strong" : "text-muted hover:bg-panel hover:text-ink"}`}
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
            <table className="w-full border-collapse text-left">
              <thead className="border-b border-line text-xs text-muted">
                <tr>
                  <th className="py-2 pr-4 font-medium">Event</th>
                  <th className="hidden py-2 pr-4 font-medium md:table-cell">Type</th>
                  <th className="hidden py-2 pr-4 text-right font-medium sm:table-cell">Progress</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="hidden py-2 font-medium md:table-cell">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {shown.map((batch) => (
                  <tr key={batch.id} className="relative hover:bg-panel">
                    <td className="py-3 pr-4">
                      {/* The link covers the whole row */}
                      <Link to={`/batches/${batch.kind}/${batch.id}`} className="font-medium after:absolute after:inset-0">
                        {batch.event_name}
                      </Link>
                      <p className="text-xs text-muted">
                        <span className="md:hidden">
                          {KIND_LABEL[batch.kind].many}, {formatDate(batch.created_at)}
                        </span>
                        <span className="hidden md:inline">{batch.template_name}</span>
                      </p>
                    </td>
                    <td className="hidden py-3 pr-4 whitespace-nowrap md:table-cell">{batch.kind === "id-card" ? "ID cards" : "Certificates"}</td>
                    <td className="hidden whitespace-nowrap py-3 pr-4 text-right tabular-nums sm:table-cell">
                      {formatNumber(batch.completed_rows)} of {formatNumber(batch.total_rows)}
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={batch.status} />
                    </td>
                    <td className="hidden whitespace-nowrap py-3 text-muted md:table-cell">{formatDate(batch.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </>
  );
}
