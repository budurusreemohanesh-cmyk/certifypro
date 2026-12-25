import { useState } from "react";
import { emailBatch, KIND_LABEL, sendTestEmail, type BatchDetail } from "../api";
import { useMe } from "../auth";
import { countOf } from "../util";
import Dialog from "./Dialog";
import { Button, inputClass, Notice, TextField } from "./ui";

export default function EmailDialog({ batch, onClose, onSent }: { batch: BatchDetail; onClose: () => void; onSent: () => void }) {
  const { me } = useMe();
  const label = KIND_LABEL[batch.kind].one;
  const waiting = batch.completed_rows - batch.email.sent;
  const [form, setForm] = useState({
    column: batch.email_column ?? "",
    subject: `Your ${label} for {event}`,
    message: `Hi {name},\n\nYour ${label} for {event} is attached.${batch.kind === "id-card" ? " Show it at the entrance, on your phone or printed." : " Congratulations!"}\n\nAnyone can check that it's genuine here:\n{link}`,
  });
  const [busy, setBusy] = useState<"test" | "all">();
  const [result, setResult] = useState<{ tone: "success" | "error"; text: string }>();

  const run = async (what: "test" | "all") => {
    setBusy(what);
    setResult(undefined);
    try {
      if (what === "test") {
        const { sent_to } = await sendTestEmail(batch.kind, batch.id, form);
        setResult({ tone: "success", text: `Test sent to ${sent_to}. It shows the first person's details.` });
      } else {
        await emailBatch(batch.kind, batch.id, form);
        onSent();
      }
    } catch (failure) {
      setResult({ tone: "error", text: (failure as Error).message });
    } finally {
      setBusy(undefined);
    }
  };

  if (!me.email_ready) {
    return (
      <Dialog title="Email isn't set up" onClose={onClose}>
        <p className="mb-5">
          {me.club.is_demo
            ? "The demo doesn't send email. In your own club, everyone gets their own card with a message you write."
            : "The person who runs this site needs to add a mail account to the server's settings. The README explains how."}
        </p>
        <Button onClick={onClose}>Close</Button>
      </Dialog>
    );
  }
  return (
    <Dialog title={`Email ${KIND_LABEL[batch.kind].many}`} subtitle="Everyone gets only their own, attached as a PDF." onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          void run("all");
        }}
      >
        <div>
          <label htmlFor="email-column" className="mb-1 block font-medium">
            Column with email addresses
          </label>
          <select id="email-column" required className={`${inputClass} w-full`} value={form.column} onChange={(event) => setForm({ ...form, column: event.target.value })}>
            <option value="">Choose a column</option>
            {batch.detected_columns.map((column) => (
              <option key={column}>{column}</option>
            ))}
          </select>
        </div>
        <TextField label="Subject" required maxLength={200} value={form.subject} onChange={(event) => setForm({ ...form, subject: event.target.value })} />
        <div>
          <label htmlFor="email-message" className="mb-1 block font-medium">
            Message
          </label>
          <textarea id="email-message" required rows={8} maxLength={5000} className={`${inputClass} w-full`} value={form.message} onChange={(event) => setForm({ ...form, message: event.target.value })} />
          <p className="mt-1 text-xs text-muted">{"{name}, {event} and {link} are filled in for each person. Replies go to you."}</p>
        </div>
        {batch.email.sent > 0 && <Notice>{countOf(batch.email.sent, "person", "people")} already got theirs and won't be emailed again.</Notice>}
        {result && <Notice tone={result.tone}>{result.text}</Notice>}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="primary" busy={busy === "all"} disabled={Boolean(busy) || waiting === 0}>
            {waiting === 0 ? "Everyone has theirs" : `Send to ${countOf(waiting, "person", "people")}`}
          </Button>
          <Button busy={busy === "test"} disabled={Boolean(busy) || !form.column} onClick={() => run("test")}>
            Send me a test
          </Button>
          <Button className="ml-auto" onClick={onClose}>
            Cancel
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
