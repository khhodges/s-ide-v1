import { useId, useRef } from "react";
import type { ReactNode } from "react";

export default function PlanningInfo({title, children}: {title: string; children: ReactNode}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  function open() {
    const modal = dialog.current;
    if (!modal) return;
    let top = 0, bottom = window.innerHeight;
    // The content-height iframe can be much taller than the visible IDE.
    // Position the modal inside its visible slice, not the full frame centre.
    try {
      const frame = window.frameElement?.getBoundingClientRect();
      if (frame) {
        top = Math.max(0, -frame.top);
        bottom = Math.min(bottom, window.parent.innerHeight - frame.top);
      }
    } catch { /* Standalone/cross-origin embedding uses its own viewport. */ }
    modal.style.top = `${top + 16}px`;
    modal.style.maxHeight = `${Math.max(100, bottom - top - 32)}px`;
    modal.showModal();
  }
  return <>
    <button type="button" className="nb-info" aria-label={`About ${title}`} aria-haspopup="dialog"
      title={`About ${title}`} onClick={open}>i</button>
    <dialog ref={dialog} aria-labelledby={titleId} className="nb-info-dialog">
      <h2 id={titleId}>{title}</h2>
      {children}
      <form method="dialog"><button type="submit" autoFocus>Close</button></form>
    </dialog>
  </>;
}
