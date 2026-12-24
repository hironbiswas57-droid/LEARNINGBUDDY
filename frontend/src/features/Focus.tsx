import { useState } from 'react';
import { useData } from '../api/queries';
import { useSession } from '../app/session';
import { useTimer } from '../app/timer';
import { Icon } from '../components/Icon';
import { Cover, Field, Panel } from '../components/ui';
import { count, minutesAndSeconds } from '../lib/format';

const SCENES = [['campfire', 'Beach campfire'], ['shore', 'Quiet shore'], ['ocean', 'Open sea'], ['meadow', 'Windy meadow'], ['tulips', 'Tulip fields'], ['none', 'No picture']] as const;
const LENGTHS = [10, 15, 25, 45, 60];

export default function Focus() {
  const { user } = useSession();
  const { timer, seconds, busy, begin, toggle, stop, end } = useTimer();
  const { data: overview } = useData(user && '/analytics/overview');
  const [chosen, setChosen] = useState(25);
  const minutes = timer?.minutes || chosen;
  const [scene, setScene] = useState(() => localStorage.getItem('learnmate-scene') || 'campfire');
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const choose = event => { setScene(event.target.value); localStorage.setItem('learnmate-scene', event.target.value); };

  return <><Cover title="Focus timer">Pick a length and a view. It keeps running while you use other screens.</Cover>
    <section className={`focus ${scene === 'none' ? 'plain' : ''}`} aria-label="Timer">
      {scene !== 'none' && (still ? <img src={`/assets/scenes/${scene}.webp`} alt="" /> : <video key={scene} src={`/assets/scenes/${scene}.mp4`} poster={`/assets/scenes/${scene}.webp`} autoPlay muted loop playsInline aria-hidden="true" />)}
      <div className="focus-clock">
        <p className="clock" role="timer" aria-label="Time left">{minutesAndSeconds(timer ? seconds : minutes * 60)}</p>
        {timer ? <div className="row">{timer.over ? <button type="button" className="button" onClick={end}>Save this round</button> : <button type="button" className="button" disabled={busy} onClick={toggle}>{timer.pausedAt ? 'Carry on' : 'Pause'}</button>}<button type="button" className="button quiet" disabled={busy} onClick={stop}>Stop without saving</button></div>
          : <button type="button" className="button" disabled={busy} onClick={() => begin(minutes)}><Icon name="timer" />Start {count(minutes, 'minute')}</button>}
      </div>
    </section>
    <div className="split even">
      <Panel title="Set it up"><div className="form fields">
        <Field label="Length"><select value={minutes} disabled={!!timer} onChange={event => setChosen(Number(event.target.value))}>{[...new Set([...LENGTHS, minutes])].sort((a, b) => a - b).map(value => <option key={value} value={value}>{value} minutes</option>)}</select></Field>
        <Field label="View"><select value={scene} onChange={choose}>{SCENES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></Field>
      </div></Panel>
      <Panel title="So far">{overview ? <p>{count(overview.today_minutes, 'minute')} today, {count(overview.week.reduce((sum, day) => sum + day.minutes, 0), 'minute')} this week. {overview.streak_days > 1 && `That is ${overview.streak_days} days in a row.`}</p> : <p className="muted">{user ? 'Your finished rounds will be counted here.' : 'The timer works without an account. Sign in to keep a record of your minutes.'}</p>}</Panel>
    </div>
  </>;
}
