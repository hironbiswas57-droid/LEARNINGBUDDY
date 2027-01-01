import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { patch, post } from '../api/client';
import { useAction, useData, useDebounced, useSearch } from '../api/queries';
import { useSession } from '../app/session';
import { notify } from '../lib/notify';
import { Checked, Cover, Empty, External, Field, Loaded, Panel } from '../components/ui';
import { count, query } from '../lib/format';

const PATH = '/curation/answers';
export default function Answers() {
  const [filters, setFilters] = useSearchParams();
  const shown = filters.get('q') || '';
  const [q, setQ] = useState(shown);
  const settled = useDebounced(q);
  const subject = filters.get('subject') || '';
  const put = (name: string, value: string) => setFilters(now => { const next = new URLSearchParams(now); if (value) next.set(name, value); else next.delete(name); return next; }, { replace: true });
  // The address follows the box, so a search can be shared. Going back to another search fills the box again.
  const last = useRef(shown);
  useEffect(() => { if (settled !== last.current) { last.current = settled; put('q', settled); } }, [settled]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (shown !== last.current) { last.current = shown; setQ(shown); } }, [shown]);
  const everything = useData<any[]>(PATH);
  const subjects = [...new Set((everything.data || []).map(item => item.subject))].sort();
  const search = query({ q: settled, subject });
  const answers = useSearch<any[]>(search ? `${PATH}?${search}` : PATH);
  const reset = () => { setQ(''); last.current = ''; setFilters({}, { replace: true }); };
  const choose = (value: string) => { setQ(value); last.current = value; setFilters({ q: value }, { replace: true }); };
  return <><Cover title="Answer library">Worked explanations with their sources. The best-checked ones come first.</Cover>
    <div className="answer-help">
      <p><strong>Explore as a guest</strong> · Search, open an explanation, then follow its source.</p>
      <details className="disclosure"><summary>Quick guide</summary><p>Type a topic or question. Narrow it by subject if you like. Open the full explanation for the steps, or use its source link to read further.</p></details>
    </div>
    <div className="filters"><Field label="Search"><input type="search" value={q} onChange={event => setQ(event.target.value)} placeholder="A topic or a question" /></Field><Field label="Subject"><select value={subject} onChange={event => put('subject', event.target.value)}><option value="">Every subject</option>{subjects.map(item => <option key={item}>{item}</option>)}</select></Field></div>
    <div className="answer-examples"><span>Try a topic</span>{['Photosynthesis', 'Why is the sky blue?'].map(value => <button type="button" className="button quiet small" key={value} onClick={() => choose(value)}>{value}</button>)}{(q || subject) && <button type="button" className="button quiet small" onClick={reset}>Clear filters</button>}</div>
    <Panel><Loaded<any[]> from={answers} empty={<Empty title="No answers match" action={<div className="row"><button type="button" className="button quiet" onClick={reset}>Clear filters</button><Link className="button" to={`/tutor?q=${encodeURIComponent(q)}`}>Ask study assistant</Link></div>}>Try a shorter topic, clear the subject filter, or take your question to the study assistant. An account is needed to ask.</Empty>}>{list => <div className="rows">{list.map(item => <Entry key={item.id} item={item} />)}</div>}</Loaded></Panel>
  </>;
}

function Entry({ item }: { item: any }) {
  const { user } = useSession();
  const vote = useAction((value: 1 | -1) => post(`${PATH}/${item.id}/feedback`, { vote: value }), { done: 'Thank you. Reviewers can see your vote.', refresh: [PATH] });
  const verify = useAction((status: string) => patch(`/admin/answers/${item.id}/verification`, { status }), { done: 'Check status saved.', refresh: [PATH] });
  const say = (value: 1 | -1) => user ? vote.run(value) : notify('Sign in to vote on answers.', 'problem');
  return <article className="stack tight">
    <div className="row"><span className="tag">{item.subject}</span><Checked status={item.verification_status} /></div>
    <h2>{item.question}</h2><p className="prose">{item.restatement}</p>
    {item.sources?.[0] && <div className="answer-source"><span>Source</span><External href={item.sources[0].url}>{item.sources[0].label}</External></div>}
    <details className="disclosure"><summary>Read the full explanation</summary><div className="stack prose">
      {[...item.prerequisites, ...item.assumptions].length > 0 && <div><h3>It helps to know</h3><ul className="bullets">{[...item.prerequisites, ...item.assumptions].map(text => <li key={text}>{text}</li>)}</ul></div>}
      <ol className="steps">{item.steps.map(step => <li key={step}>{step}</li>)}</ol>
      <p className="quote"><strong>{item.final_takeaway}</strong></p>
      {item.pitfalls.length > 0 && <div><h3>Easy mistakes</h3><ul className="bullets">{item.pitfalls.map(text => <li key={text}>{text}</li>)}</ul></div>}
      <div><h3>Sources</h3><ul className="bullets">{item.sources.map(source => <li key={source.url}><External href={source.url}>{source.label}</External></li>)}</ul></div>
    </div></details>
    <div className="row"><span className="muted">Did this help?</span><button type="button" className="button quiet small" aria-pressed={item.my_vote === 1} disabled={vote.busy} onClick={() => say(1)}>Yes ({item.helpful_count})</button><button type="button" className="button quiet small" aria-pressed={item.my_vote === -1} disabled={vote.busy} onClick={() => say(-1)}>Needs work ({item.needs_work_count})</button>
      {user?.role === 'ADMIN' && <label className="row">Check status <select style={{ width: 'auto' }} value={item.verification_status} disabled={verify.busy} onChange={event => verify.run(event.target.value)}><option value="unverified">Not checked</option><option value="ai_reviewed">Checked by AI</option><option value="community_verified">Checked by the community</option><option value="expert_verified">Checked by an expert</option></select></label>}
    </div><p className="hidden-text">{count(item.helpful_count, 'person', 'people')} found this helpful.</p>
  </article>;
}
