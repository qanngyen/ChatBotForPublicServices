import { useEffect, useId, useRef } from 'react';
import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';

interface Props {
  title: string;
  busy?: boolean;
  wide?: boolean;
  drumHeader?: boolean;
  onClose: () => void;
  children: ReactNode;
}

/** Native dialog provides focus containment, Escape handling and background inertness. */
export default function ManagementDialog({ title, busy = false, wide = false, drumHeader = false, onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    dialog.showModal();
    return () => { dialog.close(); };
  }, []);
  return createPortal(
    <dialog ref={ref} className={`management-dialog${wide ? ' management-dialog-wide' : ''}`} aria-labelledby={titleId}
      onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}
      onClick={event => { if (event.target === ref.current && !busy) onClose(); }}>
      <div className="management-dialog-shell">
        <header className={`management-dialog-header${drumHeader ? ' drum-header' : ''}`}>
          <h2 id={titleId}>{title}</h2>
          <button type="button" disabled={busy} onClick={onClose} aria-label="Đóng cửa sổ">✕</button>
        </header>
        <div className="management-dialog-body">{children}</div>
      </div>
    </dialog>, document.body,
  );
}
