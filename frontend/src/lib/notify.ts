/** Short messages at the bottom of the screen. Problems stay longer and are announced at once. */
export type Note = { id: number; text: string; kind: 'done' | 'problem' };

let notes: Note[] = [];
let next = 1;
const listeners = new Set<() => void>();
const change = (value: Note[]) => { notes = value; listeners.forEach(listener => listener()); };

export const dismiss = (id: number) => change(notes.filter(note => note.id !== id));
export function notify(text: string, kind: Note['kind'] = 'done') {
  const note = { id: next++, text, kind };
  change([...notes.filter(other => other.text !== text).slice(-2), note]);
  setTimeout(() => dismiss(note.id), kind === 'problem' ? 9000 : 5000);
}
export const noteStore = { subscribe: (listener: () => void) => { listeners.add(listener); return () => listeners.delete(listener); }, read: () => notes };
