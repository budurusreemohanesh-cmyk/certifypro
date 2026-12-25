import { useState } from "react";
import { getPhotos, uploadPhotos, type PhotoOverview } from "../api";
import { countOf, useLoad } from "../util";
import { Button, Loading, LoadError, Notice } from "./ui";

/** Shrinks a photo in the browser, so hundreds of phone pictures upload quickly. */
export async function shrinkPhoto(file: File): Promise<File> {
  try {
    const image = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, 900 / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    const context = canvas.getContext("2d")!;
    context.fillStyle = "white";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    image.close();
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    return blob ? new File([blob], file.name, { type: "image/jpeg" }) : file;
  } catch {
    return file; // the server explains what is wrong with it
  }
}

const AT_ONCE = 20;

export default function PhotosStep({ batchId, onDone, onBack }: { batchId: string; onDone: () => void; onBack: () => void }) {
  const loaded = useLoad(() => getPhotos(batchId), [batchId]);
  const [latest, setLatest] = useState<PhotoOverview>();
  const [problems, setProblems] = useState<{ file: string; reason: string }[]>([]);
  const [progress, setProgress] = useState<{ done: number; total: number }>();
  const [problem, setProblem] = useState("");
  const photos = latest ?? loaded.data;

  const upload = async (files: File[], rowIndex?: number) => {
    if (!files.length) return;
    setProblem("");
    setProblems([]);
    setProgress({ done: 0, total: files.length });
    try {
      for (let start = 0; start < files.length; start += AT_ONCE) {
        const group = await Promise.all(files.slice(start, start + AT_ONCE).map(shrinkPhoto));
        const answer = await uploadPhotos(batchId, group, rowIndex);
        setLatest(answer);
        setProblems((earlier) => [...earlier, ...(answer.problems ?? [])]);
        setProgress({ done: Math.min(files.length, start + AT_ONCE), total: files.length });
      }
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setProgress(undefined);
    }
  };

  if (!photos) return loaded.error ? <LoadError message={loaded.error} retry={loaded.reload} /> : <Loading label="Loading photos" />;
  return (
    <div className="max-w-3xl space-y-5">
      <p className="text-muted">
        Name each photo after the person's ID or full name, such as <span className="font-medium text-ink">REG-0001.jpg</span>. Then choose them all at once.
      </p>
      <label className="flex flex-col items-center gap-1 rounded-md border border-dashed border-field bg-white px-4 py-8 text-center hover:border-accent hover:bg-panel focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent">
        <span className="font-medium text-accent">{progress ? `Uploading ${progress.done} of ${progress.total}` : "Choose photos"}</span>
        <span className="text-xs text-muted">JPG or PNG, as many as you like</span>
        <input
          type="file"
          multiple
          accept="image/*"
          className="sr-only"
          disabled={Boolean(progress)}
          onChange={(event) => {
            const files = [...(event.target.files ?? [])];
            event.target.value = "";
            void upload(files);
          }}
        />
      </label>

      <p role="status" className="font-medium">
        {photos.with_photo} of {countOf(photos.total, "person has a photo", "people have a photo")}
      </p>
      {problem && <Notice tone="error">{problem}</Notice>}
      {problems.length > 0 && (
        <Notice tone="warning" title={`${countOf(problems.length, "photo")} couldn't be used`}>
          <ul className="max-h-40 overflow-y-auto">
            {problems.map(({ file, reason }, index) => (
              <li key={`${file}-${index}`}>
                <span className="break-all font-medium text-ink">{file}</span> {reason}
              </li>
            ))}
          </ul>
        </Notice>
      )}

      {photos.missing.length > 0 && (
        <section>
          <h2 className="mb-1 font-medium">Still without a photo</h2>
          <p className="mb-2 text-muted">They get a plain silhouette unless you add one.</p>
          <ul className="max-h-72 divide-y divide-line overflow-y-auto border-y border-line">
            {photos.missing.map((person) => (
              <li key={person.row_index} className="flex items-center justify-between gap-4 py-1.5">
                <span className="min-w-0 truncate">
                  {person.name || "No name"} <span className="text-muted">{person.id}</span>
                </span>
                <label className="flex min-h-9 items-center rounded-md px-3 font-medium text-accent hover:bg-accent-soft focus-within:outline-2 focus-within:outline-accent">
                  Add photo
                  <span className="sr-only"> for {person.name}</span>
                  <input
                    type="file"
                    accept="image/*"
                    className="sr-only"
                    onChange={(event) => {
                      const files = [...(event.target.files ?? [])];
                      event.target.value = "";
                      void upload(files, person.row_index);
                    }}
                  />
                </label>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="flex gap-2">
        <Button variant="primary" disabled={Boolean(progress)} onClick={onDone}>
          Continue to review
        </Button>
        <Button disabled={Boolean(progress)} onClick={onBack}>
          Back to columns
        </Button>
      </div>
    </div>
  );
}
