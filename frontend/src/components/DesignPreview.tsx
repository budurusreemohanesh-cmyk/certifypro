import { useState } from "react";
import type { Preview } from "../api";
import { SvgImage } from "./ui";

/** A design with a front/back switch when it has two sides. */
export default function DesignPreview({ preview, name }: { preview: Preview; name: string }) {
  const [side, setSide] = useState<"front" | "back">("front");
  return (
    <div>
      {preview.back && (
        <div role="group" aria-label="Card side" className="mb-3 inline-flex rounded-md bg-panel p-0.5 ring-1 ring-line">
          {(["front", "back"] as const).map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={side === option}
              onClick={() => setSide(option)}
              className={`min-h-8 rounded px-3 text-sm font-medium ${side === option ? "bg-white shadow-xs ring-1 ring-line" : "text-muted hover:text-ink"}`}
            >
              {option === "front" ? "Front" : "Back"}
            </button>
          ))}
        </div>
      )}
      <div className="flex justify-center rounded-xl border border-line bg-white p-6">
        <SvgImage
          svg={(side === "back" && preview.back) || preview.front}
          alt={`${side === "back" ? "Back" : "Front"} of ${name}`}
          className="h-auto max-h-[min(28rem,52dvh)] w-full object-contain drop-shadow-md"
        />
      </div>
    </div>
  );
}
