import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { patch, post } from '../api/client';
import { useAction, useRefresh } from '../api/queries';
import { count } from '../lib/format';
import { notify } from '../lib/notify';
import { finish, left, load, pause, resume, save, start, watchTabs, type Timer } from '../lib/timer';
import { useSession } from './session';

type Value = { timer: Timer | null; seconds: number; busy: boolean; begin: (minutes: number) => void; toggle: () => void; stop: () => void; end: () => void };
const Context = createContext<Value | null>(null);
export const useTimer = () => useContext(Context)!;
const same = (one: Timer | null, other: Timer | null) => !!one && !!other && one.id === other.id && (!!one.id || one.endsAt === other.endsAt);

/** Runs the focus round whichever screen is open, so it always ends on time and says so. */
export function TimerProvider({ children }: { children: ReactNode }) {
  const { user } = useSession();
  const owner = user?.id || 'guest';
  return <Running key={owner} owner={owner} signedIn={!!user}>{children}</Running>;
}

function Running({ owner, signedIn, children }: { owner: string; signedIn: boolean; children: ReactNode }) {
  const refresh = useRefresh();
  const [timer, setTimer] = useState<Timer | null>(() => load(owner));
  const [seconds, setSeconds] = useState(() => timer ? left(timer) : 0);
  const show = useCallback((next: Timer | null) => { setTimer(next); setSeconds(next ? left(next) : 0); }, []);
  const change = useCallback((next: Timer | null) => { save(owner, next); show(next); }, [owner, show]);
  useEffect(() => watchTabs(owner, () => show(load(owner))), [owner, show]);

  const ending = useRef(false);
  const end = useCallback(async (value: Timer) => {
    if (ending.current) return;
    ending.current = true;
    // Every open tab sees the end. The first one saves the round, and the others follow it.
    const work = async () => {
      const kept = load(owner);
      if (!same(kept, value)) return show(kept);
      try {
        const saved = value.id ? await patch(`/focus/sessions/${value.id}`, { state: 'completed' }) : null;
        change(null);
        if (saved && saved.focus_state !== 'completed') return notify('You started another round since then, so this one was not counted.', 'problem');
        notify(`${count(value.minutes, 'minute')} done. Stand up and stretch before the next round.`);
        await refresh('/analytics', '/learners');
      } catch (error) {
        change(finish(value));
        notify((error as Error).message, 'problem');
      }
    };
    try { if (navigator.locks) await navigator.locks.request('learnmate-timer', work); else await work(); }
    finally { ending.current = false; }
  }, [owner, change, show, refresh]);
  // The clock follows real time, so it stays right when the page sleeps, reloads, or is in the background.
  useEffect(() => {
    if (!timer || timer.pausedAt || timer.over) return undefined;
    const tick = () => { const now = left(timer); setSeconds(now); if (now <= 0) end(timer); };
    tick();
    const clock = setInterval(tick, 500);
    return () => clearInterval(clock);
  }, [timer, end]);

  const begin = useAction(async (minutes: number) => start(minutes, signedIn ? (await post('/focus/sessions', { planned_minutes: minutes })).id : ''), { onDone: change });
  const toggle = useAction(async () => {
    const paused = !!timer!.pausedAt;
    if (timer!.id) await patch(`/focus/sessions/${timer!.id}`, { state: paused ? 'active' : 'paused' });
    return paused ? resume(timer!) : pause(timer!);
  }, { onDone: change });
  const stop = useAction(async () => { if (timer!.id) await patch(`/focus/sessions/${timer!.id}`, { state: 'cancelled' }); }, { onDone: () => change(null) });
  const busy = begin.busy || toggle.busy || stop.busy;
  const value = useMemo<Value>(() => ({ timer, seconds, busy, begin: begin.run, toggle: toggle.run, stop: stop.run, end: () => { if (timer) end(timer); } }), [timer, seconds, busy]); // eslint-disable-line react-hooks/exhaustive-deps
  return <Context value={value}>{children}</Context>;
}
