import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { askTutor, post, remove } from '../api/client';
import { useAction, usePages, useRefresh } from '../api/queries';
import { useSession } from '../app/session';
import { Answer, ReadingLinks } from '../components/Answer';
import { Confirm } from '../components/Dialog';
import { Icon } from '../components/Icon';
import { Checked, Cover, Loaded, More, Panel, Problem, SignInFirst, STAY } from '../components/ui';
import { when } from '../lib/format';
import { notify } from '../lib/notify';
import { TUTOR_SUBJECTS } from '../lib/subjects';

type Pending = { conversation: string; question: string; text: string; checking: boolean; result?: any };
const STARTERS = ['Give me one hint, not the answer.', 'Explain it in three small steps.', 'Ask me a question to check I understood.'];
const ISSUES = [['relevance', 'It is off topic'], ['accuracy', 'Something may be wrong'], ['notation', 'Symbols or units'], ['clarity', 'Hard to follow'], ['assumptions', 'Missing assumptions'], ['depth', 'Too much or too little detail'], ['other', 'Something else']];
// Sources are only sent with a new answer, so they are kept here while the app is open.
const details = new Map<string, any>();

export default function Tutor() {
  const { user } = useSession();
  return <><Cover title="Study assistant">Ask about biology, physics, chemistry or maths. A second AI checks each answer before you rely on it.</Cover>{user ? <Desk /> : <SignInFirst title="Ask your first question">Your questions stay private to your account.</SignInFirst>}</>;
}

function Desk() {
  const { id = '' } = useParams();
  const go = useNavigate();
  // The landing page sends a question in the address. It fills the box, and nothing is sent until the person asks.
  const location = useLocation();
  const asked = new URLSearchParams(location.search).get('q')?.slice(0, 4000);
  const arrival: { question?: string; draft?: string } | null = location.state || (asked ? { draft: asked } : null);
  const refresh = useRefresh();
  const history = usePages(id && `/ai/tutor/conversations/${id}/messages`, { older: true });
  // Each conversation keeps its own unsent text and its own problem.
  const [drafts, setDrafts] = useState<Record<string, string>>({ [id]: arrival?.draft || '' });
  const [problems, setProblems] = useState<Record<string, Error | null>>({});
  const write = (conversation: string, text: string | ((now: string) => string)) => setDrafts(all => ({ ...all, [conversation]: typeof text === 'string' ? text : text(all[conversation] || '') }));
  const question = drafts[id] || '';
  const problem = problems[id];
  const [subject, setSubject] = useState('');
  const [mine, setMine] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const here = useRef(id);
  useEffect(() => { here.current = id; }, [id]);

  async function ask(text: string) {
    if (!text || (pending && !pending.result)) return;
    const from = id;
    setProblems(all => ({ ...all, [from]: null })); write(from, ''); setPending({ conversation: from, question: text, text: '', checking: false });
    try {
      const result = await askTutor({ message: text, conversation_id: from || null, subject, use_my_documents: mine }, (name, piece) => setPending(now => now && (name === 'text' ? { ...now, text: now.text + piece } : name === 'checking' ? { ...now, checking: true } : now)));
      details.set(result.message_id, result);
      setPending(now => now && { ...now, conversation: result.conversation_id, result });
      if (!from) setDrafts(({ '': next = '', ...all }) => ({ ...all, [result.conversation_id]: next })); // What was typed while waiting.
      if (here.current === from && !from) go(`/tutor/${result.conversation_id}`, { replace: true, ...STAY });
      refresh('/ai/tutor/conversations');
    } catch (error) {
      setPending(null); setProblems(all => ({ ...all, [from]: error as Error }));
      write(from, now => now || text); // Nothing was saved, so give the question back.
      if (here.current !== from) notify('Your question in another conversation was not answered. It is still there to send again.', 'problem');
    }
  }
  const sent = useRef(false);
  useEffect(() => {
    if (sent.current || !arrival) return;
    sent.current = true;
    go('.', { replace: true, state: null }); // A reload must not ask again.
    if (arrival.question) ask(arrival.question);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only the first visit matters
  }, []);

  const saved = !!pending?.result && history.items.some(item => item.id === pending.result.message_id);
  const shown = pending && !saved && pending.conversation === id ? pending : null;
  const busy = !!pending && !pending.result;
  useEffect(() => { if (shown) end.current?.scrollIntoView({ block: 'nearest' }); }, [shown?.question, shown?.checking, !!shown?.result]); // eslint-disable-line react-hooks/exhaustive-deps
  const submit = event => { event.preventDefault(); ask(question.trim()); };
  return <div className="split">
    <section className={`panel conversation ${id || shown ? '' : 'blank'}`} aria-label="Conversation">
      <div className="thread">
        {id ? <Loaded<any[]> from={{ ...history, data: shown ? history.data || [] : history.data, isPending: history.isPending && !shown }}>{items => <><More list={history}>Show earlier messages</More>{items.map(item => item.role === 'user' ? <Question key={item.id} text={item.content} /> : <Reply key={item.id} message={{ ...details.get(item.id), message_id: item.id, answer: item.content, status: item.verification_status }} />)}</>}</Loaded>
          : !shown && <div className="prose stack tight"><h2>What part is unclear?</h2><p>Say what you already understand and where you got stuck. You get a better answer that way.</p><div className="tags">{['Why do ionic compounds conduct when molten?', 'How does a lever multiply force?', 'What is the point of a derivative?'].map(text => <button type="button" key={text} className="button quiet small" onClick={() => ask(text)}>{text}</button>)}</div></div>}
        {shown && <><Question text={shown.question} />{shown.result ? <Reply message={{ ...shown.result, status: shown.result.verification?.status }} /> : <article className="reply writing"><p className="reply-state" role="status">{shown.checking ? 'Checking this answer. It may still change.' : shown.text ? 'Writing a first draft. It has not been checked yet.' : 'Looking for useful sources…'}</p>{shown.text && <Answer content={shown.text.replace(/\s?\[[RP]\d*\]?/g, '')} />}</article>}</>}
        {problem && <Problem error={problem} />}
        <div ref={end} />
      </div>
      <form className="compose" onSubmit={submit}>
        <label><span className="hidden-text">Your question</span><textarea ref={box} rows={2} value={question} onChange={event => write(id, event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event); }} maxLength={4000} placeholder={id ? 'Ask a follow-up' : 'Type your question'} /></label>
        <button className="button" disabled={busy || !question.trim()}><Icon name="send" />Ask</button>
      </form>
    </section>
    <div className="stack">
      <Panel title="Before you ask"><div className="form">
        <label className="field"><span>Subject</span><select value={subject} onChange={event => setSubject(event.target.value)}><option value="">Work it out for me</option>{TUTOR_SUBJECTS.map(item => <option key={item}>{item}</option>)}</select></label>
        <label className="check"><input type="checkbox" checked={mine} onChange={event => setMine(event.target.checked)} /><span>Use my PDFs<small>Matching passages are sent to the AI service with your question.</small></span></label>
        {id && <div className="tags">{STARTERS.map(text => <button type="button" className="button quiet small" key={text} onClick={() => { write(id, text); box.current?.focus(); }}>{text}</button>)}</div>}
      </div></Panel>
      <History current={id} />
      <p className="small">Key words from a question may be sent to Wikipedia to find background reading. Answers can be wrong, so check anything important.</p>
    </div>
  </div>;
}

const Question = ({ text }: { text: string }) => <div className="question"><span className="hidden-text">You asked: </span><p>{text}</p></div>;

function Reply({ message }: { message: any }) {
  const cited = (message.sources || []).filter(source => source.cited);
  const own = message.private_sources || [];
  return <article className="reply">
    <Checked status={message.status} />
    <Answer content={message.answer} links={message.reading_links} own={own} />
    {message.grounding?.message && <p className="hint">{message.grounding.message}</p>}
    {cited.length > 0 && <div className="reading"><h4>Sources used</h4><ul>{cited.map(source => <li key={source.ref}>{source.ref}: {source.title}</li>)}</ul></div>}
    {own.length > 0 && <div className="reading"><h4>From your PDFs</h4><ul>{own.map(source => <li key={source.ref}>{source.ref}: {source.title}, excerpt {source.chunk_index + 1}</li>)}</ul></div>}
    <ReadingLinks links={message.reading_links} />
    <ReplyFeedback id={message.message_id} order={message.subject_plan?.subject_order || []} />
  </article>;
}

function ReplyFeedback({ id, order }: { id: string; order: string[] }) {
  const [issue, setIssue] = useState('');
  const [helpful, setHelpful] = useState<boolean | null>(null);
  const report = useAction(() => post(`/ai/tutor/messages/${id}/quality-feedback`, { issue }), { done: 'Thank you. A reviewer can see your note.', onDone: () => setIssue('') });
  const rate = useAction((value: boolean) => post(`/ai/tutor/messages/${id}/subject-feedback`, { helpful: value }), { done: 'Thank you, that is saved.', onDone: (_, value) => setHelpful(value) });
  return <details className="disclosure"><summary>Something not right?</summary><div className="stack tight">
    <form className="row" onSubmit={event => { event.preventDefault(); report.run(); }}><select aria-label="What is wrong with this answer" style={{ width: 'auto' }} value={issue} onChange={event => setIssue(event.target.value)} required><option value="">Choose what is wrong</option>{ISSUES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><button className="button quiet small" disabled={!issue || report.busy}>Send</button></form>
    {order.length > 1 && <div className="row"><span>It covered {order.join(', then ')}. Was that order useful?</span>{[true, false].map(value => <button type="button" key={String(value)} className="button quiet small" aria-pressed={helpful === value} disabled={rate.busy} onClick={() => rate.run(value)}>{value ? 'Yes' : 'No'}</button>)}</div>}
  </div></details>;
}

function History({ current }: { current: string }) {
  const list = usePages('/ai/tutor/conversations');
  const go = useNavigate();
  const [asking, setAsking] = useState<any>(null);
  const drop = useAction((item: any) => remove(`/ai/tutor/conversations/${item.id}`), { done: 'Conversation deleted.', refresh: ['/ai/tutor/conversations'], onDone: (_, item) => { setAsking(null); if (item.id === current) go('/tutor'); } });
  return <Panel title="Earlier questions" action={current && <Link to="/tutor">Start a new one</Link>}>
    <Loaded<any[]> from={list} empty={<p className="muted">Your conversations are kept here so you can come back to them.</p>}>{items => <ul className="history">{items.map(item => <li key={item.id}><Link className="row-button" to={`/tutor/${item.id}`} aria-current={item.id === current ? 'true' : undefined}><span>{item.title}</span><small>{when(item.updated_at)}</small></Link><button type="button" className="icon-button" aria-label={`Delete “${item.title}”`} onClick={() => setAsking(item)}><Icon name="trash" /></button></li>)}</ul>}</Loaded>
    <More list={list} />
    {asking && <Confirm title="Delete this conversation?" action="Delete" busy={drop.busy} onConfirm={() => drop.run(asking)} onClose={() => setAsking(null)}><p>“{asking.title}” and its answers will be gone for good.</p></Confirm>}
  </Panel>;
}
