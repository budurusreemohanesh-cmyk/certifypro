import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, CircleAlert, FileWarning, PencilLine } from "lucide-react";
import { addSampleEvent, getOverview, type Overview } from "../api";
import { useMe } from "../auth";
import { Rosette } from "../components/Guilloche";
import { Button, buttonClass, DesignThumb, LoadError, Notice, Panel, Skeleton, StatusBadge } from "../components/ui";
import { countOf, formatDate, formatNumber, useLoad } from "../util";

export default function OverviewPage() {
  const { me } = useMe();
  const { data, error, reload } = useLoad(getOverview, []);
  const working = data?.recent.some((batch) => batch.status === "generating");
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(reload, 2500);
    return () => clearInterval(timer);
  }, [working, reload]);

  if (error && !data) return <LoadError message={error} retry={reload} />;
  const empty = data && data.recent.length === 0;
  return (
    <>
      <title>Overview | CertifyPro</title>
      <Hero name={me.club.name} data={data} />
      {!data ? (
        <Panel className="mt-8">
          <Skeleton label="Loading your work" />
        </Panel>
      ) : empty ? (
        <FirstSteps />
      ) : (
        <div className="mt-8 grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
          <Recent batches={data.recent} />
          <div className="space-y-8">
            <Attention items={data.attention} />
            <Attendance events={data.events} />
          </div>
        </div>
      )}
    </>
  );
}

function Hero({ name, data }: { name: string; data?: Overview }) {
  const issued = data ? data.totals.cards + data.totals.certificates : undefined;
  const figures: [label: string, value: number | undefined, to: string][] = [
    ["ID cards", data?.totals.cards, "/batches"],
    ["Certificates", data?.totals.certificates, "/batches"],
    ["Checked in", data?.totals.present, "/check-in"],
    ["Emailed", data?.totals.emailed, "/batches"],
  ];
  return (
    <section className="relative overflow-hidden rounded-2xl bg-navy text-white">
      <Rosette className="absolute -right-28 -top-24 size-[24rem] text-gold/25 xl:-right-24 xl:-top-32 xl:size-[34rem]" />
      <div className="relative px-6 pb-7 pt-8 sm:px-10 sm:pt-10">
        <h1 className="text-navy-text">{name}</h1>
        <p className="mt-2 flex flex-wrap items-baseline gap-x-4">
          <span className="font-display text-6xl font-extrabold tabular-nums sm:text-7xl">{issued === undefined ? "–" : formatNumber(issued)}</span>
          <span className="max-w-64 text-lg leading-snug text-navy-text">cards and certificates issued, each one verifiable</span>
        </p>
      </div>
      <dl className="relative grid grid-cols-2 border-t border-white/12 bg-navy/85 sm:grid-cols-4">
        {figures.map(([label, value, to], index) => (
          <div key={label} className={`relative px-6 py-4 hover:bg-white/5 sm:px-10 sm:first:pl-10 ${index % 2 ? "border-l border-white/12" : ""} ${index > 1 ? "border-t border-white/12 sm:border-t-0" : ""} ${index === 2 ? "sm:border-l" : ""}`}>
            <dt className="text-xs text-navy-text">
              <Link to={to} className="after:absolute after:inset-0 focus-visible:outline-gold">
                {label}
              </Link>
            </dt>
            <dd className="font-display text-2xl font-bold tabular-nums">{value === undefined ? "–" : formatNumber(value)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function SectionTitle({ title, to, link }: { title: string; to?: string; link?: string }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-4">
      <h2 className="font-display text-lg font-bold">{title}</h2>
      {to && (
        <Link to={to} className="font-medium text-accent hover:underline">
          {link}
        </Link>
      )}
    </div>
  );
}

function Recent({ batches }: { batches: Overview["recent"] }) {
  return (
    <section aria-label="Recent batches">
      <SectionTitle title="Recent batches" to="/batches" link="All batches" />
      <Panel>
        <ul className="divide-y divide-line">
          {batches.map((batch) => {
            const percent = batch.total_rows ? Math.round((batch.completed_rows / batch.total_rows) * 100) : 0;
            return (
              <li key={batch.id} className="group relative flex items-center gap-4 px-4 py-3.5 hover:bg-panel sm:px-5">
                <DesignThumb kind={batch.kind} id={batch.template_id} className="h-16 w-12 rounded-md ring-1 ring-line" />
                <div className="min-w-0 flex-1">
                  <Link to={`/batches/${batch.kind}/${batch.id}`} className="font-medium after:absolute after:inset-0">
                    {batch.event_name}
                  </Link>
                  <p className="text-xs text-muted">
                    {batch.kind === "id-card" ? "ID cards" : "Certificates"}, {formatDate(batch.created_at)}
                  </p>
                  <div className="mt-2 flex items-center gap-2.5 whitespace-nowrap text-xs tabular-nums text-muted">
                    <span aria-hidden className="h-1 w-20 overflow-hidden sm:w-28 rounded-full bg-line">
                      <span className={`block h-full rounded-full ${batch.status === "failed" ? "bg-bad" : "bg-accent"}`} style={{ width: `${percent}%` }} />
                    </span>
                    {formatNumber(batch.completed_rows)} of {formatNumber(batch.total_rows)}
                  </div>
                </div>
                <StatusBadge status={batch.status} />
                <ArrowRight className="size-4 text-field transition-transform group-hover:translate-x-0.5 max-sm:hidden" aria-hidden />
              </li>
            );
          })}
        </ul>
      </Panel>
    </section>
  );
}

const REASONS = {
  draft: { icon: PencilLine, text: () => "Setup isn't finished", action: "/setup" },
  failed: { icon: CircleAlert, text: () => "Couldn't be created", action: "" },
  missing_files: { icon: FileWarning, text: (count: number) => `Files missing for ${countOf(count, "person", "people")}`, action: "" },
};

function Attention({ items }: { items: Overview["attention"] }) {
  return (
    <section aria-label="Needs attention">
      <SectionTitle title="Needs attention" />
      <Panel>
        {items.length === 0 ? (
          <p className="px-5 py-6 text-muted">All clear. Every batch is finished and its files are safe.</p>
        ) : (
          <ul className="divide-y divide-line">
            {items.slice(0, 4).map((item) => {
              const { icon: Icon, text, action } = REASONS[item.reason];
              return (
                <li key={item.id} className="relative flex gap-3 px-5 py-3.5 hover:bg-panel">
                  <Icon className={`mt-0.5 size-4 shrink-0 ${item.reason === "draft" ? "text-accent" : "text-warn"}`} aria-hidden />
                  <div className="min-w-0">
                    <Link to={`/batches/${item.kind}/${item.id}${action}`} className="block truncate font-medium after:absolute after:inset-0">
                      {item.event_name}
                    </Link>
                    <p className="text-xs text-muted">{text(item.count)}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {items.length > 4 && (
          <Link to="/batches" className="block border-t border-line px-5 py-3 font-medium text-accent hover:bg-panel">
            {items.length - 4} more
          </Link>
        )}
      </Panel>
    </section>
  );
}

function Attendance({ events }: { events: Overview["events"] }) {
  if (events.length === 0) return null;
  return (
    <section aria-label="At the door">
      <SectionTitle title="At the door" to="/check-in" link="Check-in" />
      <Panel>
        <ul className="divide-y divide-line">
          {events.map((event) => {
            const percent = event.expected ? Math.round((event.present / event.expected) * 100) : 0;
            return (
              <li key={event.id} className="relative px-5 py-4 hover:bg-panel">
                <Link to={`/check-in/${event.id}`} className="block truncate font-medium after:absolute after:inset-0">
                  {event.event_name}
                </Link>
                <span aria-hidden className="mt-2.5 block h-1.5 overflow-hidden rounded-full bg-line">
                  <span className="block h-full rounded-full bg-ok" style={{ width: `${percent}%` }} />
                </span>
                <p className="mt-1.5 text-xs tabular-nums text-muted">
                  {formatNumber(event.present)} of {formatNumber(event.expected)} arrived
                </p>
              </li>
            );
          })}
        </ul>
      </Panel>
    </section>
  );
}

function FirstSteps() {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const steps: [title: string, text: string, to: string, link: string][] = [
    ["Pick a look", "Use the included badge, or drag your own design together.", "/templates/new", "New design"],
    ["Add your people", "Upload a spreadsheet. We match the columns and check every row.", "/batches/new", "New batch"],
    ["Open the doors", "Print or email the cards, then scan them with any phone.", "/check-in", "Check-in"],
  ];
  return (
    <section className="mt-8" aria-label="First steps">
      <Panel>
        <ol className="grid divide-line max-md:divide-y md:grid-cols-3 md:divide-x">
          {steps.map(([title, text, to, link], index) => (
            <li key={title} className="flex flex-col items-start p-6 sm:p-8">
              <span className="font-display text-3xl font-extrabold text-gold">{index + 1}</span>
              <h2 className="mt-3 font-display text-lg font-bold">{title}</h2>
              <p className="mb-5 mt-1 text-muted">{text}</p>
              <Link to={to} className={`${buttonClass(index === 1 ? "primary" : "secondary")} mt-auto`}>
                {link}
              </Link>
            </li>
          ))}
        </ol>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line bg-panel/60 px-6 py-4 sm:px-8">
          <p className="flex-1 basis-60 text-muted">Just looking around? Add an event with six made-up people.</p>
          <Button
            busy={busy}
            onClick={async () => {
              setBusy(true);
              setProblem("");
              try {
                navigate(`/batches/id-card/${(await addSampleEvent()).id}`);
              } catch (failure) {
                setProblem((failure as Error).message);
                setBusy(false);
              }
            }}
          >
            Add a sample event
          </Button>
        </div>
      </Panel>
      {problem && (
        <Notice tone="error" className="mt-4">
          {problem}
        </Notice>
      )}
    </section>
  );
}
