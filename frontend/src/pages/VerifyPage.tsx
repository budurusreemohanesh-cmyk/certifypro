import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CircleAlert, CircleCheck, CircleX } from "lucide-react";
import { verifyCredential, type Verification } from "../api";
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
    <div className="flex min-h-dvh flex-col bg-panel">
      <title>{credentialId ? `Verify ${credentialId} | CertifyPro` : "Verify a card or certificate | CertifyPro"}</title>
      <header className="border-b border-line bg-white px-4 py-3">
        <div className="mx-auto max-w-lg">
          <Wordmark />
        </div>
      </header>
      <main className="mx-auto w-full max-w-lg flex-1 space-y-5 px-4 py-8">
        {credentialId ? <Result key={credentialId} id={credentialId} /> : <h1 className="text-2xl font-semibold tracking-tight">Verify a card or certificate</h1>}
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
    <form onSubmit={submit} className="space-y-3 rounded-xl border border-line bg-white p-5">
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
    <section className="overflow-hidden rounded-xl border border-line bg-white">
      <div className={`flex items-center gap-3 px-5 py-4 ${state.tone}`}>
        <Icon className="size-7 shrink-0" aria-hidden />
        <h1 id="result" tabIndex={-1} className="text-lg font-semibold outline-none">
          {state.title(data.kind === "id-card" ? "ID card" : "certificate")}
        </h1>
      </div>
      <div className="p-5">
        {state.text && <p className="mb-4">{state.text}</p>}
        {data.issuer?.logo && <img src={data.issuer.logo} alt="" className="mb-4 h-14 max-w-40 object-contain" />}
        {data.name && <p className="mb-4 text-xl font-semibold">{data.name}</p>}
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
