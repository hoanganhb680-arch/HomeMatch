"use client";

import { useId, useLayoutEffect, useRef, type ReactNode } from "react";

type AquaDialogProps = {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  className?: string;
  safeFocus?: boolean;
  inline?: boolean;
};

export function AquaDialog({
  open,
  onClose,
  title,
  children,
  className,
  safeFocus = false,
  inline = false,
}: AquaDialogProps) {
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);

  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;

    if (inline) {
      if (dialog.matches(":modal")) dialog.close();
      // The desktop dock stays mounted without moving focus into it.
      dialog.setAttribute("open", "");
      return;
    }

    if (!open) {
      if (dialog.open) dialog.close();
      return;
    }

    if (dialog.matches(":modal")) return;
    if (dialog.open) dialog.removeAttribute("open");

    dialog.showModal();
    if (safeFocus) dialog.querySelector<HTMLElement>("[data-safe-focus]")?.focus();
  }, [inline, open, safeFocus]);

  return <dialog ref={ref} className={className ? `aqua-dialog ${className}` : "aqua-dialog"}
    data-inline={inline ? "" : undefined} aria-labelledby={id} onCancel={event => {
      event.preventDefault();
      onClose();
    }}>
    <header className="aqua-dialog-heading" hidden={inline}>
      <h2 id={id}>{title}</h2>
      <button className="icon-button" type="button" aria-label="Đóng" onClick={onClose}>
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.7"
          strokeLinecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
      </button>
    </header>
    <div className="aqua-dialog-body">{children}</div>
  </dialog>;
}
