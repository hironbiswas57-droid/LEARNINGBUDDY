import { useEffect, useRef, useState } from 'react';
import { patch, post, remove } from '../api/client';
import { useAction, useAll } from '../api/queries';
import { useSession } from '../app/session';
import { Confirm } from '../components/Dialog';
import { Icon } from '../components/Icon';
import { Cover, Empty, Field, Loaded, Panel, SignInFirst, Tabs, reveal } from '../components/ui';
import { calendarDate } from '../lib/format';
import { isLate, sortGoals, today, type Goal } from '../lib/goals';

const CHANGED = { refresh: ['/goals', '/analytics'] };
const BLANK = { title: '', detail: '', due_date: '' };

export default function Goals() {
  const { user } = useSession();
  return <><Cover title="Goals">Small, clear things to finish. Tick them off as you go.</Cover>{user ? <MyGoals /> : <SignInFirst title="Keep your goals in one place">Goals are saved to your account, so they are there on any device.</SignInFirst>}</>;
}

function MyGoals() {
  const goals = useAll<Goal>('/goals');
  const [show, setShow] = useState<'open' | 'done'>('open');
  const [draft, setDraft] = useState(BLANK);
  const add = useAction((sent: typeof BLANK) => post('/goals', { title: sent.title.trim(), detail: sent.detail.trim(), due_date: sent.due_date || null }), { ...CHANGED, done: 'Goal added.', undo: sent => setDraft(now => now === BLANK ? sent : now) });
  const tick = useAction((goal: Goal) => patch(`/goals/${goal.id}`, { completed: !goal.completed }), { ...CHANGED, done: goal => goal.completed ? 'Done. Well done.' : 'Back on your list.' });
  const [asking, setAsking] = useState<Goal | null>(null);
  // The row that was used goes away, so continue from the one that takes its place.
  const list = useRef<HTMLDivElement>(null);
  const next = (goal: Goal) => {
    const rows = [...(list.current?.querySelectorAll<HTMLElement>('[data-goal]') || [])];
    const at = rows.findIndex(row => row.dataset.goal === goal.id);
    const id = (rows[at + 1] || rows[at - 1])?.dataset.goal;
    return () => setTimeout(() => reveal(list.current?.querySelector<HTMLElement>(id ? `[data-goal="${id}"] input` : '.panel')), 60);
  };
  const drop = useAction((goal: Goal) => remove(`/goals/${goal.id}`), { ...CHANGED, done: 'Goal deleted.', onDone: () => setAsking(null) });
  const after = useRef<(() => void) | null>(null);
  const shownGoals = goals.data;
  useEffect(() => { after.current?.(); after.current = null; }, [shownGoals]);
  const change = (name: keyof typeof BLANK) => event => setDraft(value => ({ ...value, [name]: event.target.value }));
  return <div className="split">
    <div className="stack" ref={list}>
      <Tabs label="Goals to show" value={show} onChange={setShow} options={[['open', 'To do'], ['done', 'Done']]} />
      <Panel><Loaded<Goal[]> from={goals}>{list => {
        const rows = sortGoals(list).filter(goal => !!goal.completed === (show === 'done'));
        return rows.length ? <ul className="rows">{rows.map(goal => <li className="item" key={goal.id} data-goal={goal.id}>
          <label className="check"><input type="checkbox" checked={!!goal.completed} disabled={tick.busy} onChange={() => { after.current = next(goal); tick.run(goal); }} /><span><strong>{goal.title}</strong>{goal.detail && <small>{goal.detail}</small>}</span></label>
          <div className="row">{goal.due_date && <span className={`tag ${isLate(goal) ? 'bad' : ''}`}>{isLate(goal) ? 'Was due' : 'Due'} {calendarDate(goal.due_date)}</span>}<button type="button" className="icon-button" aria-label={`Delete ${goal.title}`} onClick={() => { after.current = next(goal); setAsking(goal); }}><Icon name="trash" /></button></div>
        </li>)}</ul> : show === 'open' ? <Empty title="Nothing left to do">Add a goal that you could finish in one sitting.</Empty> : <Empty title="No finished goals yet">Goals you tick off are kept here.</Empty>;
      }}</Loaded></Panel>
    </div>
    <Panel title="New goal"><form className="form" onSubmit={event => { event.preventDefault(); if (add.busy) return; add.run(draft); setDraft(BLANK); }}>
      <Field label="What will you finish?"><input value={draft.title} onChange={change('title')} maxLength={140} required /></Field>
      <Field label="Details (optional)"><input value={draft.detail} onChange={change('detail')} maxLength={300} /></Field>
      <Field label="By when" hint="Today, if you leave it empty."><input type="date" min={today()} value={draft.due_date} onChange={change('due_date')} /></Field>
      <button className="button" disabled={add.busy}>Add goal</button>
    </form></Panel>
    {asking && <Confirm title="Delete this goal?" action="Delete" busy={drop.busy} onConfirm={() => drop.run(asking)} onClose={() => setAsking(null)}><p>“{asking.title}” will be gone for good.{!asking.completed && ' If you have finished it, tick it off instead.'}</p></Confirm>}
  </div>;
}
