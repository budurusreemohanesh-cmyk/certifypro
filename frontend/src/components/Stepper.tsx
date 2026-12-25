import { Check } from "lucide-react";

const STEPS = ["Design", "People", "Match columns", "Photos", "Review"] as const;
type StepName = (typeof STEPS)[number];

export default function Stepper({ current, photos = false }: { current: StepName; photos?: boolean }) {
  const steps = STEPS.filter((step) => step !== "Photos" || photos);
  const at = steps.indexOf(current);
  return (
    <ol className="mb-8 flex flex-wrap gap-x-6 gap-y-2 border-b border-line pb-4">
      {steps.map((label, index) => {
        const step = index + 1;
        const done = index < at;
        const active = index === at;
        return (
          <li key={label} aria-current={active ? "step" : undefined} className={`flex items-center gap-2 ${active ? "font-medium" : "text-muted"}`}>
            <span
              className={`grid size-6 place-items-center rounded-full text-xs font-medium ${
                active ? "bg-accent text-white" : done ? "bg-accent-soft text-accent" : "bg-panel ring-1 ring-line"
              }`}
            >
              {done ? <Check className="size-3.5" aria-label="Done" /> : step}
            </span>
            {label}
          </li>
        );
      })}
    </ol>
  );
}
