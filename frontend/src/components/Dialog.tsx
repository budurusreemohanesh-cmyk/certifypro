import { useEffect, useRef, type ReactNode } from "react";

/** A window over the page. The browser keeps the keyboard inside it and closes it on Escape. */
export default function Dialog({ title, subtitle, onClose, children }: { title: string; subtitle?: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);
  return (
    <dialog
      ref={dialog}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onPointerDown={(event) => event.target === dialog.current && onClose()}
      aria-label={title}
      className="m-auto max-h-[92dvh] w-[min(34rem,calc(100vw-2rem))] rounded-xl p-0 shadow-xl"
    >
      <div className="p-5">
        <h2 className="text-lg font-semibold">{title}</h2>
        {subtitle && <p className="break-all text-muted">{subtitle}</p>}
        <div className="mt-4">{children}</div>
      </div>
    </dialog>
  );
}
