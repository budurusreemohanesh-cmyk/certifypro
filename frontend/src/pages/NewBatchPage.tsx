import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { createBatch, listTemplates, previewTemplate, type Kind, type Template } from "../api";
import Stepper from "../components/Stepper";
import UploadZone from "../components/UploadZone";
import { Button, buttonClass, Loading, LoadError, Notice, PageHeader, SvgImage, TextField } from "../components/ui";
import { useLoad } from "../util";

const prefixFrom = (eventName: string) =>
  eventName
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "-")
    .slice(0, 20)
    .replace(/^-+|-+$/g, "");

export default function NewBatchPage() {
  const [params, setParams] = useSearchParams();
  const { data: templates, error, reload } = useLoad(listTemplates, []);
  const selected = templates?.find((template) => template.id === params.get("design") && template.kind === params.get("kind"));

  return (
    <>
      <PageHeader title="New batch" back={{ to: "/batches", label: "Batches" }} />
      <Stepper current={selected ? "People" : "Design"} photos={selected?.fields.some((field) => field.key === "photo_url")} />
      {error ? (
        <LoadError message={error} retry={reload} />
      ) : !templates ? (
        <Loading label="Loading designs" />
      ) : selected ? (
        <PeopleStep template={selected} onChangeDesign={() => setParams({})} />
      ) : (
        <DesignStep templates={templates} onChoose={(template) => setParams({ kind: template.kind, design: template.id })} />
      )}
    </>
  );
}

function DesignStep({ templates, onChoose }: { templates: Template[]; onChoose: (template: Template) => void }) {
  return (
    <div className="space-y-10">
      {(["id-card", "certificate"] as Kind[]).map((kind) => (
        <section key={kind}>
          <h2 className="mb-3 text-base font-semibold">{kind === "id-card" ? "ID cards" : "Certificates"}</h2>
          <TemplateGrid templates={templates.filter((template) => template.kind === kind)} kind={kind} onChoose={onChoose} />
        </section>
      ))}
    </div>
  );
}

export function TemplateGrid({
  templates,
  kind,
  onChoose,
}: {
  templates: Template[];
  kind: Kind;
  onChoose: (template: Template) => void;
}) {
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
      {templates.map((template) => (
        <li key={template.id}>
          <button
            type="button"
            onClick={() => onChoose(template)}
            className="group flex h-full w-full flex-col overflow-hidden rounded-lg border border-line text-left hover:border-accent"
          >
            <Thumbnail template={template} />
            <span className="block flex-1 border-t border-line p-3">
              <span className="block font-medium group-hover:text-accent">{template.name}</span>
              <span className="block text-xs text-muted">
                {template.built_in ? "Included" : template.editable ? "Made here" : "Uploaded"}
              </span>
            </span>
          </button>
        </li>
      ))}
      <li>
        <Link
          to={`/templates/new?kind=${kind}`}
          className="flex h-full min-h-40 flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-field p-4 text-center font-medium text-accent hover:border-accent hover:bg-panel"
        >
          <Plus className="size-5" aria-hidden />
          New design
        </Link>
      </li>
    </ul>
  );
}

function Thumbnail({ template }: { template: Template }) {
  const { data, error } = useLoad(() => previewTemplate(template.kind, template.id), [template.kind, template.id]);
  return (
    <span className="grid h-48 w-full place-items-center bg-panel p-3 text-xs text-muted">
      {data ? <SvgImage svg={data.front} alt="" className="h-42 w-full object-contain drop-shadow-sm" /> : error ? "No preview" : null}
    </span>
  );
}

function PeopleStep({ template, onChangeDesign }: { template: Template; onChangeDesign: () => void }) {
  const navigate = useNavigate();
  const [eventName, setEventName] = useState("");
  const [customPrefix, setCustomPrefix] = useState<string>();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const prefix = customPrefix ?? prefixFrom(eventName);
  const isCard = template.kind === "id-card";

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!file) {
      setProblem("Choose the spreadsheet with your list of people.");
      return;
    }
    setBusy(true);
    setProblem("");
    try {
      const id = await createBatch({ kind: template.kind, templateId: template.id, eventName: eventName.trim(), idPrefix: prefix, file });
      navigate(`/batches/${template.kind}/${id}/setup`, { replace: true });
    } catch (failure) {
      setProblem((failure as Error).message);
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="max-w-xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-panel px-4 py-3">
        <p>
          <span className="text-muted">Design:</span> <span className="font-medium">{template.name}</span>
        </p>
        <Button variant="quiet" onClick={onChangeDesign}>
          Change
        </Button>
      </div>

      <TextField
        label="Event name"
        required
        maxLength={255}
        autoFocus
        value={eventName}
        onChange={(event) => setEventName(event.target.value)}
        hint={`Shown on the verification page${isCard ? " and in card designs that include it" : ""}.`}
      />

      <div>
        <UploadZone
          label="Spreadsheet of people"
          hint="Excel (.xlsx) or CSV, one person per row"
          extensions={[".xlsx", ".csv"]}
          file={file}
          onChange={setFile}
        />
        <p className="mt-2 text-xs text-muted">
          Not sure how to lay it out?{" "}
          <a href="/samples/participants.csv" download className="font-medium text-accent hover:underline">
            Download a sample spreadsheet
          </a>
        </p>
      </div>

      {isCard && (
        <TextField
          label="ID prefix"
          required
          maxLength={30}
          pattern="[A-Za-z0-9_\-]+"
          title="Letters, numbers and hyphens"
          value={prefix}
          onChange={(event) => setCustomPrefix(event.target.value.toUpperCase())}
          hint={`Used for people without a registration ID in the spreadsheet, for example ${prefix || "EVENT"}-000001.`}
        />
      )}

      {problem && <Notice tone="error">{problem}</Notice>}
      <div className="flex gap-2">
        <Button type="submit" variant="primary" busy={busy}>
          Upload and continue
        </Button>
        <Link to="/batches" className={buttonClass()}>
          Cancel
        </Link>
      </div>
    </form>
  );
}
