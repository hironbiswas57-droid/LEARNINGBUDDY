import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { post } from '../api/client';
import { useAction, useData, useDebounced, usePages, useSearch } from '../api/queries';
import { useSession } from '../app/session';
import { Checked, Cover, Empty, External, Field, Loaded, More, Panel, SignInFirst, STAY, Tabs } from '../components/ui';
import { dateAndTime, minutesAndSeconds, query } from '../lib/format';
import { notify } from '../lib/notify';
import { SCIENCES } from '../lib/subjects';

const TABS = [['experiments', 'Experiments'], ['guides', 'Subject guides'], ['library', 'Science library'], ['ideas', 'Three-minute ideas']] as const;

export default function Labs() {
  const { tab = 'experiments' } = useParams();
  const go = useNavigate();
  return <><Cover title="Labs and guides">Predict, try it, then explain what happened. Everything uses things you can find at home.</Cover>
    <Tabs label="Lab sections" value={tab as any} options={TABS} onChange={key => go(key === 'experiments' ? '/labs' : `/labs/${key}`, STAY)} />
    {tab === 'guides' ? <Guides /> : tab === 'library' ? <Library /> : tab === 'ideas' ? <Ideas /> : <Experiments />}
  </>;
}

function Experiments() {
  const labs = useData<any[]>('/learning/labs');
  return <Panel><Loaded<any[]> from={labs} empty={<Empty title="No experiments yet" />}>{list => <ul className="rows">{list.map(lab => <li className="item" key={lab.id}><div className="stack tight"><h2>{lab.title}</h2><p>{lab.question}</p><p className="muted">You need: {lab.materials.join(', ')}</p></div><Link className="button" to={`/labs/experiments/${lab.id}`}>Open<span className="hidden-text"> {lab.title}</span></Link></li>)}</ul>}</Loaded></Panel>;
}

const BLANK = { prediction: '', observations: '', conclusion: '' };
export function Experiment() {
  const { id } = useParams();
  const { user } = useSession();
  const labs = useData<any[]>('/learning/labs');
  const lab = labs.data?.find(item => item.id === id);
  const [notes, setNotes] = useState(BLANK);
  const save = useAction((sent: typeof BLANK) => post(`/learning/labs/${id!}/runs`, sent), { done: 'Lab notes saved.', refresh: [`/learning/labs/${id!}/runs`], undo: sent => setNotes(now => now === BLANK ? sent : now) });
  const change = (name: keyof typeof BLANK) => event => setNotes(value => ({ ...value, [name]: event.target.value }));
  return <><Cover title={lab?.title || 'Experiment'}>{lab?.question}</Cover><div><Link to="/labs">All experiments</Link></div>
    <Loaded<any[]> from={labs}>{() => !lab ? <Panel><Empty title="We could not find that experiment" action={<Link to="/labs">See all experiments</Link>} /></Panel> : <div className="split">
      <div className="stack"><div className="hint"><h2>Stay safe</h2><ul className="bullets">{lab.safety_notes.map(text => <li key={text}>{text}</li>)}</ul></div><Panel title="What to do"><ol className="steps">{lab.steps.map(step => <li key={step}>{step}</li>)}</ol></Panel>
        {user ? <Panel title="Your lab notes"><form className="form" onSubmit={event => { event.preventDefault(); if (save.busy) return; save.run(notes); setNotes(BLANK); }}><Field label="What do you think will happen?"><textarea value={notes.prediction} onChange={change('prediction')} maxLength={2000} rows={2} /></Field><Field label="What did you see?"><textarea value={notes.observations} onChange={change('observations')} maxLength={4000} required /></Field><Field label="Why did it happen?"><textarea value={notes.conclusion} onChange={change('conclusion')} maxLength={2000} /></Field><div><button className="button" disabled={save.busy}>Save notes</button></div></form></Panel> : <SignInFirst title="Keep lab notes">Sign in to save your prediction and what you saw.</SignInFirst>}
        {user && <PastNotes lab={id!} />}
      </div>
      <div className="stack"><Panel title="You need"><ul className="bullets">{lab.materials.map(item => <li key={item}>{item}</li>)}</ul></Panel>{lab.reflection_prompts.length > 0 && <Panel title="Think about"><ul className="bullets">{lab.reflection_prompts.map(text => <li key={text}>{text}</li>)}</ul></Panel>}</div>
    </div>}</Loaded>
  </>;
}

function PastNotes({ lab }: { lab: string }) {
  const runs = usePages(`/learning/labs/${lab}/runs`);
  if (!runs.items.length) return null;
  return <Panel title="Notes you saved"><div className="rows">{runs.items.map(run => <article key={run.id}><details className="disclosure"><summary>{dateAndTime(run.created_at)}</summary><dl className="stack tight prose">
    {([['prediction', 'What you expected'], ['observations', 'What you saw'], ['conclusion', 'Why it happened']] as const).map(([key, label]) => run[key] && <div key={key}><dt><strong>{label}</strong></dt><dd className="written">{run[key]}</dd></div>)}
  </dl></details></article>)}</div><More list={runs} /></Panel>;
}

function Guides() {
  const guides = useData<any[]>('/learning/guides');
  return <Loaded<any[]> from={guides} empty={<Panel><Empty title="No guides yet" /></Panel>}>{list => <div className="stack">{list.map(item => <Panel key={item.id} title={item.title} note={`${item.subject}, ${item.level.toLowerCase()}`}><div className="guide"><div><h3>How to approach it</h3><ol className="steps">{item.guide.approach.map(text => <li key={text}>{text}</li>)}</ol></div><div className="stack"><div><h3>Learn first</h3><ul className="bullets">{item.guide.prioritize.map(text => <li key={text}>{text}</li>)}</ul></div><div><h3>Practise by</h3><ul className="bullets">{item.guide.practice.map(text => <li key={text}>{text}</li>)}</ul></div></div></div></Panel>)}</div>}</Loaded>;
}

function Library() {
  const [q, setQ] = useState('');
  const [subject, setSubject] = useState('');
  const found = useSearch<any[]>(`/learning/resources?${query({ q: useDebounced(q), subject, limit: 30 })}`);
  const status = useData<any[]>('/learning/dataset-status');
  return <><div className="filters"><Field label="Search"><input type="search" value={q} onChange={event => setQ(event.target.value)} placeholder="Osmosis, friction, acids…" /></Field><Field label="Subject"><select value={subject} onChange={event => setSubject(event.target.value)}><option value="">All sciences</option>{SCIENCES.map(item => <option key={item}>{item}</option>)}</select></Field></div>
    <Panel><Loaded<any[]> from={found} empty={<Empty title="Nothing matches">Try one word, such as “energy”.</Empty>}>{list => <div className="rows">{list.map(item => <article key={item.id}><details className="disclosure"><summary>{item.title} <small>{item.subject}, {item.topic}</small></summary><div className="stack tight prose"><p>{item.summary}</p><div className="row"><Checked status={item.verification_status} />{item.source_url ? <External href={item.source_url}>{item.source_title || 'Source'}</External> : <small>{item.source_title || item.source_dataset}</small>}<Link to={`/tutor?q=${encodeURIComponent(`Explain ${item.title.toLowerCase()} to me.`)}`}>Ask about this</Link></div></div></details></article>)}</div>}</Loaded></Panel>
    {status.data && <details className="disclosure"><summary>Where this material comes from</summary><ul className="bullets">{status.data.map(item => <li key={item.source_dataset}>{item.subject}: {item.imported_records} of {item.received_records} records in use. {item.review_note}</li>)}</ul></details>}
  </>;
}

/** Counts by the clock, so a slow or sleeping page still ends on time. */
function Ideas() {
  const { user } = useSession();
  const [topic, setTopic] = useState('Make a paper bridge stronger with the same amount of paper');
  const [idea, setIdea] = useState('');
  const [ideas, setIdeas] = useState<string[]>([]);
  const [seconds, setSeconds] = useState(180);
  const [endsAt, setEndsAt] = useState(0);
  useEffect(() => {
    if (!endsAt) return undefined;
    const clock = setInterval(() => {
      const now = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
      setSeconds(now);
      if (!now) { setEndsAt(0); notify('Time is up. Pick the idea you most want to test.'); }
    }, 250);
    return () => clearInterval(clock);
  }, [endsAt]);
  const save = useAction(() => post('/learning/artifacts', { artifact_type: 'tool', title: `Ideas: ${topic}`, content: { challenge: topic, ideas, duration_seconds: 180 }, source_kind: 'timed_brainstorm' }), { done: 'Ideas saved to your study views.', refresh: ['/learning/artifacts'] });
  function toggle() {
    if (endsAt) return setEndsAt(0);
    const from = seconds || 180;
    if (!seconds) setIdeas([]);
    setSeconds(from); setEndsAt(Date.now() + from * 1000);
  }
  return <div className="split"><Panel title="Write down every idea you can" note="Go for many first. You can judge them when the time is up."><div className="form">
    <Field label="Challenge"><input value={topic} onChange={event => setTopic(event.target.value)} maxLength={180} /></Field>
    <form className="compose" onSubmit={event => { event.preventDefault(); if (idea.trim()) { setIdeas(list => [...list, idea.trim()]); setIdea(''); } }}><label><span className="hidden-text">An idea</span><input value={idea} onChange={event => setIdea(event.target.value)} maxLength={250} placeholder="One quick idea" /></label><button className="button quiet">Add</button></form>
    {ideas.length > 0 && <ol className="steps">{ideas.map((text, index) => <li key={index}>{text}</li>)}</ol>}
    {user ? <div><button type="button" className="button" disabled={!ideas.length || save.busy} onClick={() => save.run()}>Save these ideas</button></div> : <p className="muted">Sign in if you want to save your ideas.</p>}
  </div></Panel><Panel><div className="stack tight"><p className="clock" role="timer" aria-label="Time left">{minutesAndSeconds(seconds)}</p><button type="button" className="button" onClick={toggle}>{endsAt ? 'Pause' : !seconds ? 'Start again' : seconds < 180 ? 'Carry on' : 'Start three minutes'}</button></div></Panel></div>;
}
