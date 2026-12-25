import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { Camera, CameraOff, Download } from "lucide-react";
import { attendancePath, checkIn, downloadFile, getEvent, listEvents, undoCheckIn, type ScanResult } from "../api";
import { useMe } from "../auth";
import { Rosette } from "../components/Guilloche";
import { Button, EmptyState, Loading, LoadError, Notice, PageHeader, TextField } from "../components/ui";
import { formatNumber, useLoad } from "../util";

export default function CheckInPage() {
  const { eventId } = useParams();
  return eventId ? <Door key={eventId} eventId={eventId} /> : <Events />;
}

function Events() {
  const { data: events, error, reload } = useLoad(listEvents, []);
  return (
    <>
      <PageHeader title="Check-in" description="Choose an event, then scan each person's card with this device." />
      {error ? (
        <LoadError message={error} retry={reload} />
      ) : !events ? (
        <Loading label="Loading events" />
      ) : events.length === 0 ? (
        <EmptyState title="No events to check in yet">An event appears here once its ID cards have been created.</EmptyState>
      ) : (
        <ul className="max-w-3xl divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
          {events.map((event) => (
            <li key={event.id} className="relative flex items-center justify-between gap-4 px-5 py-5 hover:bg-panel">
              <Link to={`/check-in/${event.id}`} className="font-medium after:absolute after:inset-0">
                {event.event_name}
              </Link>
              <span className="whitespace-nowrap tabular-nums text-muted">
                {formatNumber(event.present)} of {formatNumber(event.expected)} here
              </span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

const time = (seconds: number) => new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" }).format(seconds * 1000);

function Door({ eventId }: { eventId: string }) {
  const { can } = useMe();
  const { data: event, error, reload } = useLoad(() => getEvent(eventId), [eventId]);
  const [result, setResult] = useState<ScanResult>();
  const [problem, setProblem] = useState("");
  const [typed, setTyped] = useState("");
  const working = useRef(false);

  const submit = useCallback(
    async (code: string) => {
      if (working.current) return;
      working.current = true;
      setProblem("");
      try {
        const next = await checkIn(eventId, code);
        setResult(next);
        navigator.vibrate?.(next.result === "welcome" ? 80 : [80, 60, 80, 60, 80]);
        void reload();
      } catch (failure) {
        setResult(undefined);
        setProblem((failure as Error).message);
      } finally {
        working.current = false;
      }
    },
    [eventId, reload],
  );

  const undo = async (cardId: string) => {
    setProblem("");
    try {
      await undoCheckIn(eventId, cardId);
      setResult(undefined);
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    }
  };

  const back = { to: "/check-in", label: "Events" };
  if (!event) {
    return (
      <>
        <PageHeader title="Check-in" back={back} />
        {error ? <LoadError message={error} retry={reload} /> : <Loading label="Opening the event" />}
      </>
    );
  }
  return (
    <>
      <PageHeader
        title={event.event_name}
        back={back}
        description={
          <span className="tabular-nums">
            <span className="font-display text-3xl font-bold text-ink">{formatNumber(event.present)}</span> of {formatNumber(event.expected)} people are here
          </span>
        }
        actions={
          can("organiser") && (
            <Button onClick={() => downloadFile(attendancePath(eventId)).catch((failure) => setProblem(failure.message))}>
              <Download className="size-4" aria-hidden />
              Attendance list
            </Button>
          )
        }
      />
      <div className="grid gap-8 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Scanner onCode={submit} />
          <div aria-live="assertive">{result && <Result result={result} onUndo={undo} />}</div>
          {problem && <Notice tone="error">{problem}</Notice>}
          <form
            className="flex items-end gap-2"
            onSubmit={(submitEvent: FormEvent) => {
              submitEvent.preventDefault();
              void submit(typed).then(() => setTyped(""));
            }}
          >
            <div className="flex-1">
              <TextField label="Or type the ID" required autoComplete="off" autoCapitalize="characters" value={typed} onChange={(change) => setTyped(change.target.value)} />
            </div>
            <Button type="submit">Check in</Button>
          </form>
        </div>

        <section aria-label="Latest arrivals">
          <h2 className="mb-3 font-display text-lg font-bold">Latest arrivals</h2>
          {event.latest.length === 0 ? (
            <p className="text-muted">Nobody has arrived yet.</p>
          ) : (
            <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-white px-4">
              {event.latest.map((person) => (
                <li key={person.card_id} className="flex items-center gap-3 py-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{person.name}</p>
                    <p className="truncate text-xs text-muted">{[person.role, person.team_name].filter(Boolean).join(", ") || person.participant_id}</p>
                  </div>
                  <span className="text-xs tabular-nums text-muted">{time(person.at)}</span>
                  <Button variant="quiet" aria-label={`Undo check-in of ${person.name}`} onClick={() => undo(person.card_id)}>
                    Undo
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}

function Result({ result, onUndo }: { result: ScanResult; onUndo: (cardId: string) => void }) {
  const looks = {
    welcome: { tone: "bg-ok", title: "Welcome" },
    repeat: { tone: "bg-warn", title: "Already checked in" },
    other_event: { tone: "bg-warn", title: "Card for another event" },
    cancelled: { tone: "bg-bad", title: "This card isn't valid" },
    unknown: { tone: "bg-bad", title: "No card with this ID" },
  }[result.result];
  return (
    <div className={`rounded-2xl p-5 text-white ${looks.tone}`}>
      <p className="font-medium">{looks.title}</p>
      {result.result === "unknown" ? (
        <p className="break-all text-lg font-semibold">{result.scanned}</p>
      ) : (
        <>
          <p className="font-display text-3xl font-bold leading-tight">{result.name}</p>
          <p>{[result.role, result.team_name].filter(Boolean).join(", ")}</p>
        </>
      )}
      {result.result === "other_event" && <p className="mt-1">It belongs to {result.event_name}.</p>}
      {result.result === "repeat" && (
        <p className="mt-1">
          At {time(result.at)}, by {result.by}.
        </p>
      )}
      {result.result === "welcome" && (
        <button type="button" className="mt-2 min-h-9 font-medium underline" onClick={() => onUndo(result.card_id)}>
          Undo
        </button>
      )}
    </div>
  );
}

/** Reads QR codes from the camera. Uses the browser's own reader where there is one. */
function Scanner({ onCode }: { onCode: (code: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [on, setOn] = useState(false);
  const [problem, setProblem] = useState("");
  const report = useRef(onCode);
  useEffect(() => {
    report.current = onCode;
  }, [onCode]);

  useEffect(() => {
    if (!on) return;
    let stopped = false;
    let stream: MediaStream | undefined;
    let timer: number;
    let last = { code: "", at: 0 };

    const run = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("The camera only works when this page is opened with https. Type the ID instead.");
      }
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      if (stopped) return stream.getTracks().forEach((track) => track.stop());
      const view = video.current!;
      view.srcObject = stream;
      await view.play();
      const read = await createReader();
      const look = async () => {
        if (stopped) return;
        const code = view.videoWidth ? await read(view).catch(() => null) : null;
        // The same card stays in view for a moment, so ignore it for a few seconds
        if (code && !stopped && (code !== last.code || Date.now() - last.at > 4000)) report.current(code);
        if (code) last = { code, at: Date.now() };
        timer = window.setTimeout(look, 150);
      };
      void look();
    };
    run().catch((failure: Error) => {
      if (stopped) return;
      setOn(false);
      setProblem(
        failure.name === "NotAllowedError"
          ? "The camera is blocked. Allow it in your browser's site settings, then try again."
          : failure.name === "NotFoundError"
            ? "This device has no camera. Type the ID instead."
            : failure.message,
      );
    });
    return () => {
      stopped = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, [on]);

  return (
    <div className="space-y-3">
      <div className="relative grid aspect-square place-items-center overflow-hidden rounded-2xl bg-navy text-white">
        {!on && <Rosette className="absolute size-[130%] text-gold/20" />}
        {on ? (
          <>
            <video ref={video} muted playsInline className="absolute inset-0 size-full object-cover" />
            <div className="pointer-events-none absolute inset-[18%] rounded-xl border-4 border-white/80" />
          </>
        ) : (
          <div className="relative px-6 text-center">
            <Camera className="mx-auto mb-4 size-9 text-gold" aria-hidden />
            <button type="button" className="min-h-12 rounded-lg bg-white px-5 font-medium text-ink hover:bg-panel" onClick={() => {
              setProblem("");
              setOn(true);
            }}>
              Start scanning
            </button>
          </div>
        )}
        {on && (
          <button type="button" className="absolute bottom-3 right-3 grid size-10 place-items-center rounded-full bg-ink/70 hover:bg-ink" aria-label="Stop the camera" onClick={() => setOn(false)}>
            <CameraOff className="size-5" aria-hidden />
          </button>
        )}
      </div>
      {problem && <Notice tone="warning">{problem}</Notice>}
    </div>
  );
}

interface NativeReader {
  detect(source: HTMLVideoElement): Promise<{ rawValue: string }[]>;
}

async function createReader(): Promise<(view: HTMLVideoElement) => Promise<string | null>> {
  const Native = (window as { BarcodeDetector?: { new (options: { formats: string[] }): NativeReader; getSupportedFormats(): Promise<string[]> } }).BarcodeDetector;
  if (Native && (await Native.getSupportedFormats()).includes("qr_code")) {
    const reader = new Native({ formats: ["qr_code"] });
    return async (view) => (await reader.detect(view))[0]?.rawValue ?? null;
  }
  const { default: jsQR } = await import("jsqr");
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  return async (view) => {
    const scale = Math.min(1, 720 / Math.max(view.videoWidth, view.videoHeight));
    canvas.width = view.videoWidth * scale;
    canvas.height = view.videoHeight * scale;
    context.drawImage(view, 0, 0, canvas.width, canvas.height);
    const { data, width, height } = context.getImageData(0, 0, canvas.width, canvas.height);
    return jsQR(data, width, height, { inversionAttempts: "dontInvert" })?.data || null;
  };
}
