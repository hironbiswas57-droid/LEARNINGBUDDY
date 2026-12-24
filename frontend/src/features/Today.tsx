import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { patch, post } from '../api/client';
import { useAction, useAll, useData } from '../api/queries';
import { useSession, useUser } from '../app/session';
import { NAV } from '../app/nav';
import { Icon } from '../components/Icon';
import { Loaded, Panel, Progress, useTitle } from '../components/ui';
import { calendarDate, count, longDate } from '../lib/format';
import { isLate, sortGoals, type Goal } from '../lib/goals';

export default function Today() {
  const { user } = useSession();
  return user ? <MyDay /> : <Welcome />;
}

/** Asking is one line on the page, because it is the thing people come for most. */
function AskLine() {
  const [question, setQuestion] = useState('');
  const go = useNavigate();
  return <form className="ask-line" onSubmit={event => { event.preventDefault(); if (question.trim()) go('/tutor', { state: { question: question.trim() } }); }}>
    <label><span className="hidden-text">Ask the study assistant</span><input value={question} onChange={event => setQuestion(event.target.value)} maxLength={4000} placeholder="What do you want to understand?" /></label>
    <button className="button">Ask</button>
  </form>;
}

function MyDay() {
  const user = useUser();
  const overview = useData('/analytics/overview');
  const goals = useAll<Goal>('/goals');
  const courses = useData<any[]>('/courses');
  const tick = useAction((goal: Goal) => patch(`/goals/${goal.id}`, { completed: !goal.completed }), { refresh: ['/goals', '/analytics'] });
  const [title, setTitle] = useState('');
  const add = useAction((text: string) => post('/goals', { title: text.trim() }), { refresh: ['/goals', '/analytics'], undo: text => setTitle(now => now || text) });
  useTitle('Today');
  const current = courses.data?.find(course => course.enrolled && course.progress < 1);
  const data = overview.data;
  return <>
    <article className="sheet">
      <h1><span>{longDate(new Date())}</span></h1>
      <p className="sheet-line">Hello {user.display_name.split(' ')[0]}. {data ? data.today_minutes ? `You have studied for ${count(data.today_minutes, 'minute')} today.` : 'A few minutes is enough to start.' : ''}</p>
      <AskLine />
      <h2 className="sheet-line">To do</h2>
      <Loaded<Goal[]> from={goals}>{list => {
        const shown = sortGoals(list).filter(goal => !goal.completed).slice(0, 6);
        return shown.length ? <ul className="ticks">{shown.map(goal => <li key={goal.id}>
          <label><input type="checkbox" checked={false} disabled={tick.busy} onChange={() => tick.run(goal)} /><span>{goal.title}</span></label>
          {goal.due_date && <small className={isLate(goal) ? 'late' : ''}>{isLate(goal) ? 'Was due' : 'Due'} {calendarDate(goal.due_date)}</small>}
        </li>)}</ul> : <p className="sheet-line muted">{list.length ? 'Everything is ticked off.' : 'Write down one small thing to finish today.'}</p>;
      }}</Loaded>
      <form className="sheet-add" onSubmit={event => { event.preventDefault(); if (add.busy || !title.trim()) return; add.run(title); setTitle(''); }}><label><span className="hidden-text">New goal</span><input value={title} onChange={event => setTitle(event.target.value)} maxLength={140} placeholder="Add something to do" /></label><button className="link" disabled={add.busy || !title.trim()}>Add</button><Link to="/goals">All goals</Link></form>
    </article>
    <div className="split even">
      <Panel title="Carry on" action={<Link to="/courses">All courses</Link>}>
        <Loaded<any[]> from={courses}>{() => current
          ? <div className="stack tight"><h3>{current.title}</h3><Progress value={current.progress} label={`Progress in ${current.title}`} /><p className="muted">{Math.round(current.progress * 100)}% of {count(current.lesson_count, 'lesson')} done</p><div><Link className="button" to={`/courses/${current.id}`}>Next lesson</Link></div></div>
          : <div className="stack tight"><p className="muted">You have no course on the go. They are short, and you can stop at any point.</p><div><Link className="button quiet" to="/courses">Choose a course</Link></div></div>}</Loaded>
      </Panel>
      <Panel title="This week" action={<Link to="/focus">Start the timer</Link>}><Loaded<any> from={overview}>{value => <Week data={value} />}</Loaded></Panel>
    </div>
  </>;
}

function Week({ data }: { data: any }) {
  const target = data.daily_target_minutes || 0;
  const most = Math.max(target, ...data.week.map(day => day.minutes), 1);
  const total = data.week.reduce((sum, day) => sum + day.minutes, 0);
  return <div className="stack tight">
    <ol className="week" aria-label="Minutes studied each day">{data.week.map(day => <li key={day.date}><b>{day.minutes || ''}</b><span className={day.minutes >= target && target ? 'met' : ''} style={{ height: `${(day.minutes / most) * 5.5}rem` }} aria-hidden="true" /><small>{day.day}</small><span className="hidden-text">{count(day.minutes, 'minute')}</span></li>)}</ol>
    <p>{count(total, 'minute')} this week. {data.streak_days > 1 ? `You have studied ${data.streak_days} days in a row.` : ''} <span className="muted">Your daily aim is {count(target, 'minute')}.</span></p>
  </div>;
}

function Welcome() {
  useTitle('LearnMate');
  return <>
    <article className="sheet">
      <h1><span>{longDate(new Date())}</span></h1>
      <p className="sheet-line">Look around without an account. You need one to save work, ask the study assistant, and join other people.</p>
      <div className="row sheet-actions"><Link className="button" to="/sign-up">Create a free account</Link><Link className="button quiet" to="/sign-in">Sign in</Link></div>
    </article>
    {NAV.filter(group => group.area !== 'you').map(group => <section key={group.area} className={`shelf area-${group.area}`} aria-label={group.title}>
      <h2>{group.title}</h2>
      <ul>{group.entries.filter(entry => entry.about).map(entry => <li key={entry.to}><Link to={entry.to}><Icon name={entry.icon} /><span><strong>{entry.label}</strong><small>{entry.about}</small></span></Link></li>)}</ul>
    </section>)}
  </>;
}
