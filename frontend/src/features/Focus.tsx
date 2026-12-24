import { useCallback, useEffect, useRef, useState } from 'react';
import { patch, post } from '../api/client';
import { useAction, useData, useRefresh } from '../api/queries';
import { useSession } from '../app/session';
import { Icon } from '../components/Icon';
import { Cover, Field, Panel } from '../components/ui';
import { count, minutesAndSeconds } from '../lib/format';
import { notify } from '../lib/notify';
import { finish, left, load, pause, resume, save, start, type Timer } from '../lib/timer';

const SCENES = [['campfire', 'Beach campfire'], ['shore', 'Quiet shore'], ['ocean', 'Open sea'], ['meadow', 'Windy meadow'], ['tulips', 'Tulip fields'], ['none', 'No picture']] as const;
const LENGTHS = [10, 15, 25, 45, 60];

export default function Focus() {
  const { user } = useSession();
  const owner = user?.id || 'guest';
  const refresh = useRefresh();
  const { data: overview } = useData(user && '/analytics/overview');
  const [minutes, setMinutes] = useState(25);
  const [scene, setScene] = useState(() => localStorage.getItem('learnmate-scene') || 'campfire');
  const [timer, setTimer] = useState<Timer | null>(() => load(owner));
  const [seconds, setSeconds] = useState(() => timer ? left(timer) : 0);
  const change = useCallback((next: Timer | null) => { save(owner, next); setTimer(next); setSeconds(next ? left(next) : 0); }, [owner]);

  // The clock follows real time, so it stays right when the page sleeps, reloads, or is in the background.
  const ending = useRef(false);
  const end = useCallback(async (value: Timer) => {
    if (ending.current) return;
    ending.current = true;
    try {
      const saved = value.id ? await patch(`/focus/sessions/${value.id}`, { state: 'completed' }) : null;
      change(null);
      if (saved && saved.focus_state !== 'completed') return notify('You started another round since then, so this one was not counted.', 'problem');
      notify(`${count(value.minutes, 'minute')} done. Stand up and stretch before the next round.`);
      await refresh('/analytics', '/learners');
    } catch (error) {
      change(finish(value));
      notify((error as Error).message, 'problem');
    } finally { ending.current = false; }
  }, [change, refresh]);
  useEffect(() => {
    if (!timer || timer.pausedAt || timer.over) return undefined;
    const tick = () => { const now = left(timer); setSeconds(now); if (now <= 0) end(timer); };
    tick();
    const clock = setInterval(tick, 500);
    return () => clearInterval(clock);
  }, [timer, end]);

  const begin = useAction(async () => start(minutes, user ? (await post('/focus/sessions', { planned_minutes: minutes })).id : ''), { onDone: change });
  const toggle = useAction(async () => {
    const paused = !!timer!.pausedAt;
    if (timer!.id) await patch(`/focus/sessions/${timer!.id}`, { state: paused ? 'active' : 'paused' });
    return paused ? resume(timer!) : pause(timer!);
  }, { onDone: change });
  const stop = useAction(async () => { if (timer!.id) await patch(`/focus/sessions/${timer!.id}`, { state: 'cancelled' }); }, { onDone: () => change(null) });
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const choose = event => { setScene(event.target.value); localStorage.setItem('learnmate-scene', event.target.value); };

  return <><Cover title="Focus timer">Pick a length and a view. One task, one tab, until the clock runs out.</Cover>
    <section className={`focus ${scene === 'none' ? 'plain' : ''}`} aria-label="Timer">
      {scene !== 'none' && (still ? <img src={`/assets/scenes/${scene}.webp`} alt="" /> : <video key={scene} src={`/assets/scenes/${scene}.mp4`} poster={`/assets/scenes/${scene}.webp`} autoPlay muted loop playsInline aria-hidden="true" />)}
      <div className="focus-clock">
        <p className="clock" role="timer" aria-label="Time left">{minutesAndSeconds(timer ? seconds : minutes * 60)}</p>
        {timer ? <div className="row">{timer.over ? <button type="button" className="button" onClick={() => end(timer)}>Save this round</button> : <button type="button" className="button" disabled={toggle.busy} onClick={() => toggle.run()}>{timer.pausedAt ? 'Carry on' : 'Pause'}</button>}<button type="button" className="button quiet" disabled={stop.busy} onClick={() => stop.run()}>Stop without saving</button></div>
          : <button type="button" className="button" disabled={begin.busy} onClick={() => begin.run()}><Icon name="timer" />Start {count(minutes, 'minute')}</button>}
      </div>
    </section>
    <div className="split even">
      <Panel title="Set it up"><div className="form fields">
        <Field label="Length"><select value={minutes} disabled={!!timer} onChange={event => setMinutes(Number(event.target.value))}>{LENGTHS.map(value => <option key={value} value={value}>{value} minutes</option>)}</select></Field>
        <Field label="View"><select value={scene} onChange={choose}>{SCENES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></Field>
      </div></Panel>
      <Panel title="So far">{overview ? <p>{count(overview.today_minutes, 'minute')} today, {count(overview.week.reduce((sum, day) => sum + day.minutes, 0), 'minute')} this week. {overview.streak_days > 1 && `That is ${overview.streak_days} days in a row.`}</p> : <p className="muted">{user ? 'Your finished rounds will be counted here.' : 'The timer works without an account. Sign in to keep a record of your minutes.'}</p>}</Panel>
    </div>
  </>;
}
