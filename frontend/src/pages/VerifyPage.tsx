import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CircleAlert, CircleCheck, CircleX } from "lucide-react";
import { verifyCredential, type Verification } from "../api";
import { Band, Rosette } from "../components/Guilloche";
import { Wordmark } from "../components/Shell";
import { Button, Loading, LoadError, TextField } from "../components/ui";
import { formatDate, useLoad } from "../util";

export default function VerifyPage() {
  const { credentialId } = useParams();
  const [params] = useSearchParams();
  const oldLinkId = params.get("id");
  // Cards printed before December 2026 link to /verify?id=...
  if (!credentialId && oldLinkId) {
    return <Navigate to={`/verify/${encodeURIComponent(oldLinkId)}`} replace />;
  }
  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden bg-panel">
      <div aria-hidden className="absolute inset-x-0 top-0 h-72 overflow-hidden bg-navy">
        <Rosette className="absolute -right-32 -top-40 size-[38rem] text-gold/20" />
      </div>
      <title>{credentialId ? `Verify ${credentialId} | CertifyPro` : "Verify a card or certificate | CertifyPro"}</title>
      <header className="relative py-6">
        <div className="mx-auto max-w-lg px-4">
          <Wordmark light />
        </div>
      </header>
      <main className="relative mx-auto w-full max-w-lg flex-1 space-y-5 px-4 pb-10 pt-4">
        {credentialId ? <Result key={credentialId} id={credentialId} /> : <h1 className="font-display text-3xl font-bold text-white">Check a card or certificate</h1>}
        <Lookup key={`form-${credentialId}`} secondary={Boolean(credentialId)} />
      </main>
    </div>
  );
}

function Lookup({ secondary }: { secondary: boolean }) {
  const [id, setId] = useState("");
  const navigate = useNavigate();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (id.trim()) navigate(`/verify/${encodeURIComponent(id.trim())}`);
  };
  return (
    <form onSubmit={submit} className="space-y-3 rounded-2xl border border-line bg-white p-6">
      <TextField
        label={secondary ? "Check another ID" : "ID"}
        hint="Printed under the QR code on a card, or on the certificate."
        required
        autoComplete="off"
        value={id}
        onChange={(event) => setId(event.target.value)}
      />
      <Button type="submit" variant={secondary ? "secondary" : "primary"} className="w-full">
        Verify
      </Button>
    </form>
  );
}

const STATES: Record<Verification["state"], { title: (what: string) => string; tone: string; icon: typeof CircleCheck; text?: string }> = {
  valid: { title: (what) => `This ${what} is genuine`, tone: "bg-ok text-white", icon: CircleCheck },
  revoked: {
    title: (what) => `This ${what} was cancelled`,
    tone: "bg-bad text-white",
    icon: CircleX,
    text: "The organisers cancelled it. Don't accept it.",
  },
  pending: {
    title: (what) => `This ${what} isn't ready yet`,
    tone: "bg-warn text-white",
    icon: CircleAlert,
    text: "The organisers haven't finished issuing it.",
  },
  not_found: {
    title: () => "No record found",
    tone: "bg-bad text-white",
    icon: CircleX,
    text: "No card or certificate has this ID. Check that it was typed correctly.",
  },
};

function Result({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => verifyCredential(id), [id]);
  // Move screen readers to the answer once it arrives
  useEffect(() => {
    if (data) document.getElementById("result")?.focus();
  }, [data]);

  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading label="Checking" />;

  const state = STATES[data.state];
  const Icon = state.icon;
  const rows: [string, string][] = [
    ...(data.event ? [["Event", data.event] as [string, string]] : []),
    ...data.details,
    ...(data.issuedAt ? [["Issued", formatDate(data.issuedAt)] as [string, string]] : []),
    ["ID", data.id],
    ...(data.issuer ? [["Issued by", data.issuer.name] as [string, string]] : []),
  ];
  return (
    <section className="overflow-hidden rounded-2xl bg-white shadow-xl ring-1 ring-line">
      <div className={`relative flex items-center gap-3.5 overflow-hidden px-6 py-5 ${state.tone}`}>
        <Band className="absolute inset-0 size-full text-white/20" />
        <Icon className="relative size-9 shrink-0" aria-hidden />
        <h1 id="result" tabIndex={-1} className="relative font-display text-xl font-bold outline-none">
          {state.title(data.kind === "id-card" ? "ID card" : "certificate")}
        </h1>
      </div>
      <div className="p-6">
        {state.text && <p className="mb-4">{state.text}</p>}
        {data.issuer?.logo && <img src={data.issuer.logo} alt="" className="mb-4 h-14 max-w-40 object-contain" />}
        {data.name && <p className="mb-5 font-display text-2xl font-bold">{data.name}</p>}
        <dl className="space-y-2.5">
          {rows.map(([term, value]) => (
            <div key={term} className="grid grid-cols-[7rem_minmax(0,1fr)] gap-3">
              <dt className="text-muted">{term}</dt>
              <dd className="break-words">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
