import { useEffect, useRef, useSyncExternalStore } from 'react';
import { dismiss, noteStore } from '../lib/notify';
import { Icon } from './Icon';

/** The popover layer keeps messages above open dialogs. */
export function Notes() {
  const notes = useSyncExternalStore(noteStore.subscribe, noteStore.read);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const layer = ref.current;
    if (!layer?.showPopover) return;
    if (layer.matches(':popover-open')) layer.hidePopover();
    if (notes.length) layer.showPopover();
  }, [notes]);
  return <div ref={ref} className="notes" popover="manual" role="status" aria-live="polite">{notes.map(note => <div key={note.id} className={`note ${note.kind === 'problem' ? 'problem-note' : ''}`}><span>{note.text}</span><button type="button" className="icon-button" aria-label="Dismiss message" onClick={() => dismiss(note.id)}><Icon name="close" /></button></div>)}</div>;
}
