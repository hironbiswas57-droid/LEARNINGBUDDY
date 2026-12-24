import { useEffect, useRef } from 'react';
import { ApiError, openStream } from './client';

const RETRY = [1000, 3000, 10000, 30000];

/**
 * Calls `onChange` when something in `topic` changes. Also calls it now and then, in case an update was missed:
 * every `slow` ms while connected, or every `fast` ms while live updates are unavailable.
 */
export function useLive(topic: string | null | undefined | false, onChange: () => void, { fast = 5000, slow = 30000 } = {}) {
  const latest = useRef(onChange);
  useEffect(() => { latest.current = onChange; });
  useEffect(() => {
    if (!topic) return undefined;
    const stop = new AbortController();
    let timer: ReturnType<typeof setInterval>;
    let failures = 0;
    const change = () => { if (!stop.signal.aborted) latest.current(); };
    const refreshEvery = (ms: number) => { clearInterval(timer); timer = setInterval(change, ms); };
    refreshEvery(fast);
    (async () => {
      while (!stop.signal.aborted) {
        try {
          await openStream(topic, stop.signal, event => {
            failures = 0;
            // Opening counts as a change, because something may have happened while disconnected.
            if (event === 'open') refreshEvery(slow);
            change();
          });
        } catch (error) {
          if (stop.signal.aborted) return;
          if (error instanceof ApiError && [400, 401, 403, 404].includes(error.status)) { refreshEvery(fast); return; }
          failures += 1;
        }
        if (stop.signal.aborted) return;
        refreshEvery(fast);
        await new Promise(resolve => setTimeout(resolve, failures ? RETRY[Math.min(failures, RETRY.length) - 1] : 200));
      }
    })();
    return () => { stop.abort(); clearInterval(timer); };
  }, [topic, fast, slow]);
}
