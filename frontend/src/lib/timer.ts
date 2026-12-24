/** A focus round, kept in this browser so it survives a reload. Times are in milliseconds. */
export type Timer = { id: string; minutes: number; endsAt: number; pausedAt: number; over: boolean };
const KEY = 'learnmate-timer-';

export const start = (minutes: number, id: string, now = Date.now()): Timer => ({ id, minutes, endsAt: now + minutes * 60_000, pausedAt: 0, over: false });
export const pause = (timer: Timer, now = Date.now()): Timer => ({ ...timer, pausedAt: now });
export const resume = (timer: Timer, now = Date.now()): Timer => ({ ...timer, endsAt: timer.endsAt + now - timer.pausedAt, pausedAt: 0 });
/** The time is up, but the round could not be saved yet. */
export const finish = (timer: Timer): Timer => ({ ...timer, over: true });
export const left = (timer: Timer, now = Date.now()) => timer.over ? 0 : Math.max(0, Math.ceil((timer.endsAt - (timer.pausedAt || now)) / 1000));

export function load(owner: string): Timer | null {
  try { return JSON.parse(localStorage.getItem(KEY + owner) || 'null'); }
  catch { return null; }
}
/** Calls back when another tab starts, pauses, or ends the round. */
export function watchTabs(owner: string, change: () => void) {
  const listen = (event: StorageEvent) => { if (event.key === KEY + owner) change(); };
  window.addEventListener('storage', listen);
  return () => window.removeEventListener('storage', listen);
}
export function save(owner: string, timer: Timer | null) {
  if (timer) localStorage.setItem(KEY + owner, JSON.stringify(timer));
  else localStorage.removeItem(KEY + owner);
}
