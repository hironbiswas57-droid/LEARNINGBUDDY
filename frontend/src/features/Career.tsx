import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { post } from '../api/client';
import { useAction, useData } from '../api/queries';
import { useSession } from '../app/session';
import { Choices, Cover, Empty, Field, Loaded, Panel, Progress } from '../components/ui';
import { fullDate } from '../lib/format';

export default function Career() {
  const { user } = useSession();
  const tasks = useData<any[]>('/career/simulations');
  const portfolio = useData(user && '/career/portfolio');
  return <><Cover title="Career lab">Small tasks taken from real jobs. Make a decision, then explain it.</Cover><div className="split">
    <Panel title="Choose a task"><Loaded<any[]> from={tasks} empty={<Empty title="No tasks yet" />}>{list => <ul className="rows">{list.map(task => <li className="item" key={task.id}><div className="stack tight"><h3>{task.title}</h3><p>{task.role === task.title ? "About" : `${task.role}, about`} {task.duration_minutes} minutes</p><ul className="tags"><li className="tag">{task.skill}</li>{!!task.passed && <li className="tag good">Passed</li>}</ul></div><Link className="button" to={`/career/${task.id}`}>{task.attempt_count ? 'Try again' : 'Start'}<span className="hidden-text"> {task.title}</span></Link></li>)}</ul>}</Loaded></Panel>
    <Panel title="Your badges">{!user ? <p className="muted">You can try every task without an account. Sign in to keep your work and earn a badge.</p> : <Loaded<any> from={portfolio}>{value => <div className="stack tight"><Progress value={value.completed_simulations / Math.max(1, value.total_simulations)} label="Tasks passed" /><p>{value.completed_simulations} of {value.total_simulations} tasks passed</p>{value.credentials.map(item => <div key={item.id}><strong>{item.title}</strong><p className="muted">{item.credential_code}, earned {fullDate(item.issued_at)}</p></div>)}<small>Badges mark practice inside LearnMate. They are not a professional qualification.</small></div>}</Loaded>}</Panel>
  </div></>;
}

export function CareerTask() {
  const { id } = useParams();
  const { user } = useSession();
  const go = useNavigate();
  const tasks = useData<any[]>('/career/simulations');
  const task = tasks.data?.find(item => item.id === id);
  const [choice, setChoice] = useState('');
  const [reason, setReason] = useState('');
  const [result, setResult] = useState<any>(null);
  const review = useAction(() => post(`/career/simulations/${id!}/attempts`, { selected_option: choice, response: reason }), { refresh: ['/career'], onDone: setResult, done: value => value.credential ? 'You earned a badge.' : value.saved ? 'Your work is saved.' : 'Here is your feedback.' });
  return <><Cover title={task?.title || 'Career task'}>{task && `${task.role === task.title ? "About" : `${task.role}, about`} ${task.duration_minutes} minutes`}</Cover><div><Link to="/career">All tasks</Link></div>
    <Loaded<any[]> from={tasks}>{() => !task ? <Panel><Empty title="We could not find that task" /></Panel> : <div className="split"><div className="stack">
      <Panel title="The situation"><p className="prose">{task.scenario}</p></Panel>
      <Panel><form className="form" onSubmit={event => { event.preventDefault(); review.run(); }}><Choices legend={task.task} name="choice" options={task.options} value={choice} onChange={setChoice} /><Field label="Why did you choose that?" hint="Name the evidence you used, and what you would check next."><textarea value={reason} onChange={event => setReason(event.target.value)} minLength={24} maxLength={2500} required /></Field><div><button className="button" disabled={review.busy}>{review.busy ? 'Reading your answer…' : 'Get feedback'}</button></div></form></Panel>
    </div><div className="stack">{result ? <Panel title={result.passed ? 'You passed' : 'A good first try'} note={`${result.score} points`}><div className="stack tight" role="status"><p>{result.feedback}</p><ul className="marks">{result.rubric.map(item => <li key={item.label} className={item.met ? 'met' : ''}><span className="hidden-text">{item.met ? 'Done: ' : 'To work on: '}</span>{item.label}</li>)}</ul>{result.credential && <p className="hint"><strong>{result.credential.title}</strong><br />{result.credential.credential_code}</p>}{result.saved && result.xp_awarded > 0 && <p>You earned {result.xp_awarded} points.</p>}{user && <div><button type="button" className="button quiet" onClick={() => go('/tutor', { state: { draft: `Help me reflect on this ${task.role} practice task. My answer was: ${reason}`.slice(0, 1800) } })}>Talk it through with the assistant</button></div>}</div></Panel> : <Panel title="What it practises"><ul className="tags">{task.skills.map(skill => <li className="tag" key={skill}>{skill}</li>)}</ul></Panel>}<small>Your answers stay in your account. Feedback is a learning aid, not a hiring decision.</small></div></div>}</Loaded>
  </>;
}
