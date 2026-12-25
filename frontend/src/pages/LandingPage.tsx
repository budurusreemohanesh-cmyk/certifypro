import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { getOptions, tryDemo } from "../api";
import { useAuth } from "../auth";
import { Rosette } from "../components/Guilloche";
import { Wordmark } from "../components/Shell";
import { Button, buttonClass, Notice } from "../components/ui";
import { ItemView } from "../editor/DesignSvg";
import { starterDesign } from "../editor/design";
import { useLoad } from "../util";

const card = starterDesign("id-card", false);
const certificate = starterDesign("certificate", true);

/** Real designs from the editor, not a picture of them. */
function Sample({ side, className, label }: { side: "card" | "back" | "certificate"; className: string; label: string }) {
  const design = side === "certificate" ? certificate : card;
  const { items, background } = side === "back" ? card.sides.back! : design.sides.front;
  return (
    <svg viewBox={`0 0 ${design.width} ${design.height}`} role="img" aria-label={label} className={`rounded-lg bg-white shadow-xl ring-1 ring-line ${className}`}>
      <rect width={design.width} height={design.height} fill={background} />
      {items.map((item) => (
        <ItemView key={item.id} item={item} kind={side === "certificate" ? "certificate" : "id-card"} sample />
      ))}
    </svg>
  );
}

const STEPS = [
  ["Design it", "Drag names, photos and QR codes into place, or bring your own artwork."],
  ["Add your people", "Upload the spreadsheet you already have. Columns are matched for you."],
  ["Print or email", "Get print-ready sheets, or send everyone their own copy."],
  ["Open the doors", "Volunteers scan cards with a phone. Repeat scans are caught."],
];

export default function LandingPage() {
  const { me, refresh } = useAuth();
  const { data: options } = useLoad(getOptions, []);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  if (me) return <Navigate to={me.role === "volunteer" ? "/check-in" : "/overview"} replace />;

  const demo = async () => {
    setBusy(true);
    setProblem("");
    try {
      await tryDemo();
      await refresh();
    } catch (failure) {
      setProblem((failure as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="relative min-h-dvh overflow-hidden bg-white">
      <div aria-hidden className="absolute inset-x-0 top-0 h-[46rem] overflow-hidden bg-navy lg:h-[42rem]">
        <Rosette className="absolute -right-40 -top-24 size-[60rem] text-gold/20" />
      </div>
      <title>CertifyPro | ID cards and certificates for events</title>
      <header className="relative z-10 mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-5 sm:px-8">
        <Wordmark light />
        <nav aria-label="Account" className="flex items-center gap-2">
          <Link to="/verify" className={"rounded-lg px-4 py-2 font-medium text-navy-text hover:text-white focus-visible:outline-gold max-sm:hidden"}>
            Verify a card
          </Link>
          <Link to="/login" className={buttonClass()}>
            Sign in
          </Link>
        </nav>
      </header>

      <main>
        <section className="mx-auto relative grid max-w-7xl items-center gap-12 px-4 py-10 sm:px-8 lg:grid-cols-[minmax(0,1fr)_34rem] lg:py-20">
          <div>
            <h1 className="max-w-2xl font-display text-4xl font-extrabold leading-[1.08] text-white sm:text-6xl">Event ID cards and certificates from one spreadsheet</h1>
            <p className="mt-6 max-w-lg text-lg text-navy-text">
              For clubs, colleges and hackathons. Make everyone's card in one go, and let anyone check that it's genuine.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              {options?.signup && (
                <Link to="/signup" className={buttonClass("primary")}>
                  Create a club account
                </Link>
              )}
              {options?.demo && (
                <Button busy={busy} onClick={demo}>
                  Try the demo
                </Button>
              )}
            </div>
            {options?.demo && <p className="mt-3 text-xs text-navy-text">The demo needs no account. It uses made-up people and is deleted after a day.</p>}
            {problem && (
              <Notice tone="error" className="mt-4 max-w-lg">
                {problem}
              </Notice>
            )}
          </div>
          <div className="relative mx-auto aspect-[10/9] w-full max-w-[34rem]">
            <Sample side="certificate" label="Sample certificate" className="absolute right-0 top-0 w-[72%]" />
            <Sample side="back" label="Back of a sample ID card with a QR code" className="absolute bottom-0 right-[8%] w-[34%]" />
            <Sample side="card" label="Front of a sample ID card" className="absolute bottom-[3%] left-0 w-[46%]" />
          </div>
        </section>

        <section aria-label="How it works" className="relative bg-panel">
          <ol className="mx-auto grid max-w-7xl gap-8 px-4 py-14 sm:grid-cols-2 sm:px-8 lg:grid-cols-4">
            {STEPS.map(([title, text], index) => (
              <li key={title}>
                <h2 className="font-display text-lg font-bold">
                  <span className="mr-2 tabular-nums text-accent">{index + 1}</span>
                  {title}
                </h2>
                <p className="mt-1 text-muted">{text}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>
    </div>
  );
}
