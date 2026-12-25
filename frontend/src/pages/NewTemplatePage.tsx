import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { previewTemplate, uploadTemplate, type Kind, type Preview, type Template } from "../api";
import DesignPreview from "../components/DesignPreview";
import UploadZone from "../components/UploadZone";
import { Button, buttonClass, Notice, PageHeader, TextField } from "../components/ui";

const SAMPLE: Record<Kind, string> = {
  "id-card": "/samples/id-card-template.svg",
  certificate: "/samples/certificate-template.svg",
};

const TAGS: Record<Kind, [tag: string, meaning: string][]> = {
  "id-card": [
    ["{{NAME}}", "Person's name"],
    ["{{TEAM_NAME}}", "Any spreadsheet column, named your way"],
    ["{{EVENT_NAME}}", "Event name, filled in for you"],
    ["{{PARTICIPANT_ID}}", "Card ID, filled in for you"],
    ["{{QR_CODE}}", "QR code, used as the address of an image"],
  ],
  certificate: [
    ["{{NAME}}", "Person's name"],
    ["{{COURSE}}", "Any spreadsheet column, named your way"],
    ["{{CERTIFICATE_ID}}", "Certificate ID, filled in for you"],
    ["{{ISSUED_DATE}}", "Today's date, filled in for you"],
    ["{{VERIFICATION_URL}}", "Verification link, filled in for you"],
  ],
};

export default function NewTemplatePage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const kind: Kind = params.get("kind") === "certificate" ? "certificate" : "id-card";
  const [name, setName] = useState("");
  const [front, setFront] = useState<File | null>(null);
  const [back, setBack] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [result, setResult] = useState<{ template: Template; preview?: Preview }>();

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!front) {
      setProblem("Choose your SVG design file.");
      return;
    }
    setBusy(true);
    setProblem("");
    try {
      const template = await uploadTemplate(kind, name.trim(), front, kind === "id-card" ? back : null);
      // The design is saved at this point, so a preview problem must not look like a failed upload
      const preview = await previewTemplate(kind, template.id).catch(() => undefined);
      setResult({ template, preview });
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const header = <PageHeader title={result ? result.template.name : "New design"} back={{ to: "/templates", label: "Designs" }} />;

  if (result) {
    const { template, preview } = result;
    return (
      <>
        {header}
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="space-y-5">
            <Notice tone="success" title="Design saved">
              Check the preview, then use it for a batch.
            </Notice>
            <div>
              <h2 className="mb-2 font-medium">Filled from your spreadsheet</h2>
              {template.fields.length ? (
                <ul className="divide-y divide-line border-y border-line">
                  {template.fields.map((field) => (
                    <li key={field.key} className="flex justify-between py-2">
                      {field.label}
                      <span className="text-muted">{field.required ? "Required" : "Optional"}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <Notice tone="warning">
                  No placeholders were found, so every certificate will look the same. Add tags such as {"{{NAME}}"} as plain text and upload it again.
                </Notice>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Link to={`/batches/new?kind=${kind}&design=${template.id}`} className={buttonClass("primary")}>
                Start a batch
              </Link>
              <Link to="/templates" className={buttonClass()}>
                See all designs
              </Link>
            </div>
          </div>
          {preview && <DesignPreview preview={preview} name={template.name} />}
        </div>
      </>
    );
  }

  return (
    <>
      {header}
      <fieldset className="mb-8 max-w-xl">
        <legend className="mb-1 font-medium">What is it for?</legend>
        <div className="flex gap-2">
          {(["id-card", "certificate"] as Kind[]).map((option) => (
            <label
              key={option}
              className="flex min-h-10 flex-1 items-center gap-2 rounded-md border border-line px-3 font-medium has-checked:border-accent has-checked:bg-accent-soft"
            >
              <input
                type="radio"
                name="kind"
                className="accent-accent"
                checked={kind === option}
                onChange={() => setParams({ kind: option }, { replace: true })}
              />
              {option === "id-card" ? "ID cards" : "Certificates"}
            </label>
          ))}
        </div>
      </fieldset>

      <section className="mb-10">
        <h2 className="text-base font-semibold">Design it here</h2>
        <p className="mb-4 mt-1 text-muted">Start from a ready-made layout, then drag things into place.</p>
        <div className="flex flex-wrap gap-4">
          {(kind === "id-card" ? (["portrait", "landscape"] as const) : (["landscape", "portrait"] as const)).map((layout) => (
            <button
              key={layout}
              type="button"
              className="group flex w-40 flex-col items-center gap-3 rounded-xl border border-line bg-white p-5 font-medium hover:border-accent"
              onClick={() => navigate(`/templates/design?kind=${kind}&layout=${layout}`)}
            >
              <span className="grid h-24 place-items-center">
                <span
                  className={`block rounded border-2 border-field bg-panel group-hover:border-accent group-hover:bg-accent-soft ${
                    layout === "portrait" ? "h-24 w-15" : "h-15 w-24"
                  }`}
                />
              </span>
              {layout === "portrait" ? "Portrait" : "Landscape"}
            </button>
          ))}
        </div>
      </section>

      <h2 className="mb-4 border-t border-line pt-8 text-base font-semibold">Or upload an SVG file</h2>
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <form onSubmit={submit} className="max-w-xl space-y-6">
          <TextField
            label="Design name"
            required
            maxLength={255}
            placeholder={kind === "id-card" ? "Volunteer pass" : "Certificate of completion"}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />

          <UploadZone
            label={kind === "id-card" ? "Front side" : "Certificate"}
            hint="SVG with embedded images"
            extensions={[".svg"]}
            file={front}
            onChange={setFront}
          />
          {kind === "id-card" && (
            <UploadZone
              label="Back side (optional)"
              hint="Leave empty to get a plain back with the QR code"
              extensions={[".svg"]}
              file={back}
              onChange={setBack}
            />
          )}

          {problem && <Notice tone="error">{problem}</Notice>}
          <Button type="submit" variant="primary" busy={busy}>
            Upload design
          </Button>
        </form>

        <aside>
          <h2 className="font-medium">Preparing your SVG</h2>
          <p className="mt-1 text-muted">
            In Figma, Illustrator or Inkscape, type these tags where each person's details should go. Export as SVG and keep text as text, not outlines.
          </p>
          <dl className="mt-4 space-y-3">
            {TAGS[kind].map(([tag, meaning]) => (
              <div key={tag}>
                <dt>
                  <code className="rounded bg-panel px-1.5 py-0.5 text-xs ring-1 ring-line">{tag}</code>
                </dt>
                <dd className="mt-0.5 text-muted">{meaning}</dd>
              </div>
            ))}
          </dl>
          <a href={SAMPLE[kind]} download className="mt-5 inline-block font-medium text-accent hover:underline">
            Download a sample design
          </a>
        </aside>
      </div>
    </>
  );
}
