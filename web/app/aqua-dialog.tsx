"use client";

import {useBackLayer} from "./workspace-history";

import { useId, useLayoutEffect, useRef, type ReactNode } from "react";

type AquaDialogProps = {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  className?: string;
  safeFocus?: boolean;
  inline?: boolean;
  panelId?: string;
  depth?: number;
};

export function AquaDialog({
  open,
  onClose,
  title,
  children,
  className,
  safeFocus = false,
  inline = false,
  panelId, depth,
}: AquaDialogProps) {
  useBackLayer(open && !panelId, onClose, depth);
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);

  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;

    if (inline) {
      delete dialog.dataset.modal;
      if (dialog.matches(":modal")) dialog.close();
      // Inline panels do not move focus when they open.
      if (open) dialog.setAttribute("open", "");
      else dialog.removeAttribute("open");
      return;
    }

    if (!open) {
      if (dialog.open) dialog.close();
      return;
    }

    if (dialog.matches(":modal")) return;
    if (dialog.open) dialog.removeAttribute("open");

    // A responsive panel can become modal while a child dialog is already on the top layer.
    // Reopen the children in nesting order so the active one stays interactive.
    const children = Array.from(dialog.querySelectorAll<HTMLDialogElement>("dialog:modal"));
    const focused = document.activeElement;
    for (const child of [...children].reverse()) child.close();
    dialog.showModal();
    dialog.dataset.modal = "";
    for (const child of children) child.showModal();
    if (children.length && focused instanceof HTMLElement) focused.focus({preventScroll: true});
    else if (safeFocus) dialog.querySelector<HTMLElement>("[data-safe-focus]")?.focus();
  }, [inline, open, safeFocus]);

  return <dialog ref={ref} id={panelId} role={inline ? "complementary" : undefined} className={className ? `aqua-dialog ${className}` : "aqua-dialog"}
    data-inline={inline ? "" : undefined} aria-labelledby={id} onCancel={event => {
      if (event.target !== event.currentTarget) return;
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
