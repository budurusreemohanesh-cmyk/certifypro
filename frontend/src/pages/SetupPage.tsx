import { useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import {
  generateBatch,
  getBatch,
  getSettings,
  getTemplate,
  KIND_LABEL,
  previewTemplate,
  saveMapping,
  validateBatch,
  type BatchDetail,
  type Kind,
  type Template,
  type Validation,
} from "../api";
import { useMe } from "../auth";
import DesignPreview from "../components/DesignPreview";
import PhotosStep from "../components/PhotosStep";
import Stepper from "../components/Stepper";
import { Button, inputClass, Loading, LoadError, Notice, PageHeader, Panel } from "../components/ui";
import { countOf, formatNumber, isPrivateAddress, useLoad } from "../util";

type Mapping = Record<string, string>;

export default function SetupPage() {
  const params = useParams();
  const kind: Kind = params.kind === "certificate" ? "certificate" : "id-card";
  const id = params.batchId!;
  const { data, error, reload } = useLoad(async () => {
    const batch = await getBatch(kind, id, { limit: 1 });
    return { batch, template: await getTemplate(kind, batch.template_id) };
  }, [kind, id]);

  if (!data) {
    return (
      <>
        <PageHeader title="Set up batch" back={{ to: "/batches", label: "Batches" }} />
        {error ? <LoadError message={error} retry={reload} /> : <Loading label="Loading your spreadsheet" />}
      </>
    );
  }
  // Setup is locked once anything has been issued
  if (data.batch.completed_rows > 0 || data.batch.status === "generating") {
    return <Navigate to={`/batches/${kind}/${id}`} replace />;
  }
  return <Setup batch={data.batch} template={data.template} />;
}

function Setup({ batch, template }: { batch: BatchDetail; template: Template }) {
  const saved = Object.keys(batch.column_mapping).length ? batch.column_mapping : (batch.suggested_mapping ?? {});
  // Ignore saved columns that the spreadsheet doesn't have
  const [mapping, setMapping] = useState<Mapping>(() =>
    Object.fromEntries(Object.entries(saved).filter(([, column]) => batch.detected_columns.includes(column))),
  );
  const [validation, setValidation] = useState<Validation>();
  const [step, setStep] = useState<"Match columns" | "Photos" | "Review">("Match columns");
  const usesPhotos = batch.uses_photos ?? false;

  return (
    <>
      <PageHeader title={batch.event_name} back={{ to: "/batches", label: "Batches" }} />
      <Stepper current={step} photos={usesPhotos} />
      {batch.detected_columns.length === 0 ? (
        <Notice tone="error" title="The spreadsheet for this batch is missing">
          It was deleted from storage. <Link to="/batches/new" className="font-medium text-accent underline">Create a new batch</Link> with the same file.
        </Notice>
      ) : step === "Photos" ? (
        <PhotosStep batchId={batch.id} onDone={() => setStep("Review")} onBack={() => setStep("Match columns")} />
      ) : step === "Review" ? (
        <Review
          batch={batch}
          template={template}
          mapping={mapping}
          validation={validation}
          onBack={() => setStep(usesPhotos ? "Photos" : "Match columns")}
        />
      ) : (
        <Match
          batch={batch}
          template={template}
          mapping={mapping}
          onChange={setMapping}
          onDone={(result) => {
            setValidation(result);
            setStep(usesPhotos ? "Photos" : "Review");
          }}
        />
      )}
    </>
  );
}

function Match({
  batch,
  template,
  mapping,
  onChange,
  onDone,
}: {
  batch: BatchDetail;
  template: Template;
  mapping: Mapping;
  onChange: (mapping: Mapping) => void;
  onDone: (validation?: Validation) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const missing = template.fields.filter((field) => field.required && !mapping[field.key]);
  const example = batch.sample_records[0]?.data ?? {};

  const next = async () => {
    setBusy(true);
    setProblem("");
    try {
      await saveMapping(batch.kind, batch.id, mapping);
      onDone(batch.kind === "id-card" ? await validateBatch(batch.id) : undefined);
    } catch (failure) {
      setProblem((failure as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="max-w-3xl">
      <p className="mb-4 text-muted">
        Choose which spreadsheet column fills each part of the design. We've matched the ones we recognised.
      </p>
      <Panel>
      <table className="w-full border-collapse text-left [&_td:first-child]:pl-5 [&_td:last-child]:pr-5 [&_th:first-child]:pl-5">
        <thead className="border-b border-line bg-panel/60 text-xs text-muted">
          <tr>
            <th className="w-1/3 py-2 pr-4 font-medium">In the design</th>
            <th className="py-2 pr-4 font-medium">Spreadsheet column</th>
            <th className="hidden w-1/4 py-2 font-medium sm:table-cell">First person</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {template.fields.map((field) => (
            <tr key={field.key}>
              <td className="py-2.5 pr-4">
                <label htmlFor={`field-${field.key}`} className="font-medium">
                  {field.label}
                </label>
                {!field.required && (
                  <span className="block text-xs text-muted">
                    {field.key === "registration_id" && batch.kind === "id-card"
                      ? "Becomes the card's ID"
                      : field.key === "photo_url"
                        ? "Photo file names, if your sheet has them"
                        : "Optional"}
                  </span>
                )}
              </td>
              <td className="py-2.5 pr-4">
                <select
                  id={`field-${field.key}`}
                  className={`${inputClass} w-full`}
                  value={mapping[field.key] ?? ""}
                  onChange={(event) => {
                    const { [field.key]: _, ...rest } = mapping;
                    onChange(event.target.value ? { ...rest, [field.key]: event.target.value } : rest);
                  }}
                >
                  <option value="">{field.required ? "Choose a column" : "Leave blank"}</option>
                  {batch.detected_columns.map((column) => (
                    <option key={column}>{column}</option>
                  ))}
                </select>
              </td>
              <td className="hidden max-w-0 truncate py-2.5 text-muted sm:table-cell">{example[mapping[field.key]]}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </Panel>

      {problem && (
        <Notice tone="error" className="mt-5">
          {problem}
        </Notice>
      )}
      <div className="mt-6 flex flex-wrap items-center gap-3">
        <Button variant="primary" busy={busy} disabled={missing.length > 0} onClick={next}>
          Continue
        </Button>
        {missing.length > 0 && <p className="text-muted">Choose a column for {missing.map((field) => field.label).join(", ")}.</p>}
      </div>
    </div>
  );
}

function Review({
  batch,
  template,
  mapping,
  validation,
  onBack,
}: {
  batch: BatchDetail;
  template: Template;
  mapping: Mapping;
  validation?: Validation;
  onBack: () => void;
}) {
  const navigate = useNavigate();
  const { me } = useMe();
  const label = KIND_LABEL[batch.kind];
  const invalid = validation?.invalid_rows_count ?? 0;
  const [skipInvalid, setSkipInvalid] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const { data: settings } = useLoad(getSettings, []);
  const preview = useLoad(() => {
    // Show the first person who will really get a card
    const skipped = new Set(validation?.invalid_row_indices);
    const first = batch.sample_records.find((record) => !skipped.has(record.row_index));
    const person = first?.data ?? {};
    const values = Object.fromEntries(Object.entries(mapping).map(([key, column]) => [key, person[column] ?? ""]));
    if (batch.kind === "id-card") {
      values.participant_id = values.registration_id || `${batch.id_prefix}-000001`;
    }
    return previewTemplate(batch.kind, template.id, values, batch.event_name, first && { batchId: batch.id, rowIndex: first.row_index });
  }, []);

  // The spreadsheet row count, because batch totals already leave out skipped rows
  const total = validation?.total_rows ?? batch.total_rows;
  const count = total - (skipInvalid ? invalid : 0);
  const blocked = invalid > 0 && !skipInvalid;

  const create = async () => {
    setBusy(true);
    setProblem("");
    try {
      await saveMapping(batch.kind, batch.id, mapping, skipInvalid ? validation?.invalid_row_indices : []);
      await generateBatch(batch.kind, batch.id);
      navigate(`/batches/${batch.kind}/${batch.id}`, { replace: true });
    } catch (failure) {
      setProblem((failure as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="space-y-5">
        <dl className="divide-y divide-line rounded-xl border border-line bg-white px-5 py-1">
          {[
            ["Design", template.name],
            ["People in the spreadsheet", formatNumber(total)],
            ["Fields filled in", `${Object.keys(mapping).length} of ${template.fields.length}`],
          ].map(([term, value]) => (
            <div key={term} className="flex justify-between gap-4 py-2.5">
              <dt className="text-muted">{term}</dt>
              <dd className="text-right font-medium">{value}</dd>
            </div>
          ))}
        </dl>

        {invalid > 0 && (
          <div className="rounded-lg bg-warn-soft p-4">
            <h2 className="font-medium">{countOf(invalid, "row has a problem", "rows have problems")}</h2>
            <ul className="mt-2 max-h-48 list-disc space-y-1 overflow-y-auto pl-5 text-muted">
              {validation!.row_errors.slice(0, 50).map((row) => (
                <li key={row.row_index}>{row.errors.join(" ")}</li>
              ))}
            </ul>
            {invalid > 50 && <p className="mt-2 text-muted">And {formatNumber(invalid - 50)} more.</p>}
            <label className="mt-3 flex items-center gap-2 font-medium">
              <input
                type="checkbox"
                className="size-4 accent-accent"
                checked={skipInvalid}
                onChange={(event) => setSkipInvalid(event.target.checked)}
              />
              Skip {invalid === 1 ? "this row" : "these rows"} and create the rest
            </label>
          </div>
        )}

        {settings && isPrivateAddress(settings.public_app_url) && (
          <Notice
            tone="warning"
            title="Phones won't be able to open the verification link"
            action={
              me.user.is_admin && (
                <Link to="/settings" className="font-medium text-accent hover:underline">
                  Set web address
                </Link>
              )
            }
          >
            It points to {settings.public_app_url}, which only works on this computer. Set the real address before you print.
          </Notice>
        )}

        {problem && <Notice tone="error">{problem}</Notice>}
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" busy={busy} disabled={blocked || count === 0} onClick={create}>
            Create {countOf(count, label.one)}
          </Button>
          <Button disabled={busy} onClick={onBack}>
            Back
          </Button>
          {blocked && <p className="basis-full text-muted">Fix the spreadsheet, or skip the rows with problems.</p>}
        </div>
      </div>

      <section aria-label="Preview">
        <h2 className="mb-3 font-medium">Preview</h2>
        {preview.data ? (
          <DesignPreview preview={preview.data} name={`the first ${label.one}`} />
        ) : preview.error ? (
          <LoadError message={preview.error} retry={preview.reload} />
        ) : (
          <Loading label="Drawing preview" />
        )}
      </section>
    </div>
  );
}
