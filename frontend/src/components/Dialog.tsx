import { useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Icon } from './Icon';

/**
 * A modal dialog. The browser keeps focus inside, closes it with Escape, and puts focus back afterwards.
 * It is rendered at the page root so the styles of the surrounding content do not apply.
 */
export function Dialog({ title, onClose, children, className = '', area = '', bare = false, keep = false, closable = true }: { title: string; onClose: () => void; children: ReactNode; className?: string; area?: string; bare?: boolean; /** Something has been typed, so a click outside does not close it. */ keep?: boolean; closable?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    const opener = document.activeElement as HTMLElement | null;
    dialog.showModal();
    return () => { dialog.close(); if (opener?.isConnected) opener.focus(); };
  }, []);
  return createPortal(
    <dialog ref={ref} className={`${className} ${area}`} aria-label={title} onClose={event => { if (!closable && event.target === ref.current) ref.current?.showModal(); }} onCancel={event => { if (event.target === ref.current) { event.preventDefault(); onClose(); } }} onMouseDown={event => { if (event.target !== ref.current) return; event.preventDefault(); /* or the click would take the focus away again */ if (!keep) onClose(); }}>
      {bare ? children : <div className="dialog-body">
        <div className="dialog-head"><h2>{title}</h2>{closable && <button type="button" className="icon-button" aria-label="Close" onClick={onClose}><Icon name="close" /></button>}</div>
        {children}
      </div>}
    </dialog>, document.body);
}

export function Confirm({ title, children, action, busy, onConfirm, onClose }: { title: string; children: ReactNode; action: string; busy?: boolean; onConfirm: () => void; onClose: () => void }) {
  return <Dialog title={title} onClose={onClose}><div>{children}</div><div className="row"><button type="button" className="button danger" disabled={busy} onClick={onConfirm}>{action}</button><button type="button" className="button quiet" onClick={onClose}>Cancel</button></div></Dialog>;
}
