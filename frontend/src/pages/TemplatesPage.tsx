import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { deleteTemplate, listTemplates, type Kind, type Template } from "../api";
import Dialog from "../components/Dialog";
import { Button, buttonClass, Loading, LoadError, Notice, PageHeader } from "../components/ui";
import { useLoad } from "../util";
import { TemplateGrid } from "./NewBatchPage";

export default function TemplatesPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { data: templates, error, reload } = useLoad(listTemplates, []);
  const [chosen, setChosen] = useState<Template>();
  const [problem, setProblem] = useState("");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const saved = templates?.find((template) => template.id === params.get("saved"));

  const close = () => {
    setChosen(undefined);
    setProblem("");
    setAsking(false);
  };
  const remove = async (template: Template) => {
    setBusy(true);
    try {
      await deleteTemplate(template.kind, template.id);
      close();
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
      setAsking(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Designs"
        description="The look of your cards and certificates. Use one design for as many batches as you like."
        actions={
          <Link to="/templates/new" className={buttonClass("primary")}>
            <Plus className="size-4" aria-hidden />
            New design
          </Link>
        }
      />
      {saved && (
        <Notice
          tone="success"
          className="mb-6"
          action={
            <Link to={`/batches/new?kind=${saved.kind}&design=${saved.id}`} className={buttonClass()}>
              Start a batch
            </Link>
          }
        >
          {saved.name} is saved.
        </Notice>
      )}
      {error ? (
        <LoadError message={error} retry={reload} />
      ) : !templates ? (
        <Loading label="Loading designs" />
      ) : (
        <div className="space-y-10">
          {(["id-card", "certificate"] as Kind[]).map((kind) => (
            <section key={kind}>
              <h2 className="mb-4 font-display text-lg font-bold">{kind === "id-card" ? "ID cards" : "Certificates"}</h2>
              <TemplateGrid kind={kind} templates={templates.filter((template) => template.kind === kind)} onChoose={setChosen} />
            </section>
          ))}
        </div>
      )}
      {chosen && (
        <Dialog title={chosen.name} onClose={close}>
          <p className="text-muted">
            {chosen.built_in
              ? "This design comes with CertifyPro. To make your own, start a new design."
              : chosen.editable
                ? "Made in the design editor."
                : "Uploaded as a file. To change it, edit the original and upload it again."}
          </p>
          {problem && (
            <Notice tone="error" className="mt-4">
              {problem}
            </Notice>
          )}
          {asking ? (
            <div className="mt-5 rounded-lg bg-bad-soft p-4">
              <p className="font-medium">Delete {chosen.name}?</p>
              <p className="text-muted">This can't be undone.</p>
              <div className="mt-3 flex gap-2">
                <Button className="border-bad text-bad" busy={busy} onClick={() => remove(chosen)}>
                  Delete design
                </Button>
                <Button onClick={() => setAsking(false)}>Keep it</Button>
              </div>
            </div>
          ) : (
            <div className="mt-5 flex flex-wrap gap-2">
              <Button variant="primary" onClick={() => navigate(`/batches/new?kind=${chosen.kind}&design=${chosen.id}`)}>
                Start a batch
              </Button>
              {chosen.editable && <Button onClick={() => navigate(`/templates/design/${chosen.kind}/${chosen.id}`)}>Edit</Button>}
              {!chosen.built_in && (
                <Button className="text-bad" onClick={() => setAsking(true)}>
                  Delete
                </Button>
              )}
              <Button className="ml-auto" onClick={close}>
                Close
              </Button>
            </div>
          )}
        </Dialog>
      )}
    </>
  );
}
