import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { patch, post } from '../api/client';
import { useAction, useData, usePages } from '../api/queries';
import { useSession } from '../app/session';
import { Answer, ReadingLinks } from '../components/Answer';
import { Chat } from '../components/Chat';
import { Checked, Cover, Empty, External, Field, Loaded, More, Panel, SignInFirst, STAY, Tabs, useReveal } from '../components/ui';
import { when } from '../lib/format';

const TABS = [['read', 'Research to read'], ['ask', 'Ask about it'], ['circles', 'Study circles']] as const;

export default function Curiosity() {
  const { tab = 'read' } = useParams();
  const go = useNavigate();
  const { user } = useSession();
  // Circles are for some age groups only. Anyone else would find an empty tab.
  const circles = useData<any[]>(user && '/communities/rooms');
  const tabs = TABS.filter(([key]) => key !== 'circles' || tab === 'circles' || !circles.data || circles.data.length > 0);
  return <><Cover title="Curiosity">Odd and wonderful research, explained. Follow whatever catches your eye.</Cover>
    <Tabs label="Curiosity sections" value={tab as any} options={tabs} onChange={key => go(key === 'read' ? '/curiosity' : `/curiosity/${key}`, STAY)} />
    {tab === 'ask' ? <Ask /> : tab === 'circles' ? <Circles /> : <Shelf />}
  </>;
}

function Shelf() {
  const { user } = useSession();
  const shelf = useData('/curiosity/articles');
  const mark = useAction((article: any, event: string) => post(`/curiosity/articles/${article.id}/events`, { event }), { refresh: ['/curiosity/articles'] });
  const prefer = useAction((on: boolean) => patch('/curiosity/preferences', { recommendations_enabled: on }), { done: 'Preference saved.', refresh: ['/curiosity'] });
  return <><Loaded<any> from={shelf}>{({ articles }) => <ul className="articles">{articles.map(article => <li key={article.id} className="panel stack tight">
    <div className="row spread"><span className="tag">{article.topic}</span><small>{article.reading_minutes || 4} min read</small></div>
    <h2>{article.title}</h2><p>{article.hook}</p>
    <details className="disclosure" onToggle={event => { if (user && event.currentTarget.open) mark.run(article, 'view'); }}><summary>What they found</summary><p>{article.summary}</p><p className="muted">Published by {article.source_name}</p></details>
    <div className="row"><External href={article.source_url}>Read the original</External><Link to={`/curiosity/ask?q=${encodeURIComponent(`Help me understand this research: ${article.title}. `)}`}>Ask about it</Link>{user && <button type="button" className="button quiet small" aria-pressed={!!article.saved} onClick={() => mark.run(article, article.saved ? 'unsave' : 'save')}>{article.saved ? 'Saved' : 'Save'}</button>}</div>
  </li>)}</ul>}</Loaded>
    {user && shelf.data && <label className="check"><input type="checkbox" checked={!!shelf.data.recommendations_enabled} disabled={prefer.busy} onChange={event => prefer.run(event.target.checked)} /><span>Choose articles based on what I read<small>Only used for your own shelf. You can turn it off at any time.</small></span></label>}
  </>;
}

function Ask() {
  const { user } = useSession();
  const start = useSearchParams()[0].get('q')?.slice(0, 2000) || '';
  const [solution, reveal] = useReveal<HTMLDivElement>();
  const [question, setQuestion] = useState(start);
  const [answer, setAnswer] = useState<any>(null);
  const ask = useAction(() => post('/curiosity/untangle', { question: question.trim(), conversation_id: answer?.conversation_id || null }), { refresh: ['/curiosity/questions', '/ai/tutor'], onDone: result => { setAnswer(result); setQuestion(''); reveal(); } });
  if (!user) return <SignInFirst title="Ask about anything you read">Your questions and answers are saved to your account.</SignInFirst>;
  return <div className="split"><div className="stack">
    <Panel title="What are you wondering?"><form className="form" onSubmit={event => { event.preventDefault(); if (question.trim()) ask.run(); }}><label><span className="hidden-text">Your question</span><textarea value={question} onChange={event => setQuestion(event.target.value)} maxLength={2000} required /></label><div className="row"><button className="button" disabled={ask.busy}>{ask.busy ? 'Thinking it through…' : 'Ask'}</button></div></form>
      {!answer && <div className="tags" style={{ marginTop: '1rem' }}>{['How do crows work out how to make tools?', 'Do groups think better after a quiet moment?', 'Where do new ideas come from?'].map(text => <button type="button" className="button quiet small" key={text} onClick={() => setQuestion(text)}>{text}</button>)}</div>}</Panel>
    {answer && <div ref={solution}><Solution result={answer} /></div>}
  </div><Asked /></div>;
}

function Solution({ result }: { result: any }) {
  const deck = result.solution_deck || {};
  const rate = useAction((helpful: boolean) => post(`/curiosity/questions/${result.id}/feedback`, { helpful }), { done: 'Thank you, that is saved.' });
  return <Panel title={result.question || result.prompt} action={<Checked status={result.verification?.status || result.verification_status} />}><div className="stack">
    {deck.start_here && <p className="hint">{deck.start_here}</p>}
    <Answer content={deck.explanation || result.answer} links={result.reading_links} />
    {deck.try_next && <div><h3>Try next</h3><p>{deck.try_next}</p></div>}
    <ReadingLinks links={result.reading_links} />
    <div className="row"><span className="muted">Did this help?</span><button type="button" className="button quiet small" onClick={() => rate.run(true)}>Yes</button><button type="button" className="button quiet small" onClick={() => rate.run(false)}>Not really</button></div>
  </div></Panel>;
}

function Asked() {
  const list = usePages('/curiosity/questions');
  return <Panel title="Asked before"><Loaded<any[]> from={list} empty={<p className="muted">Questions you ask here are kept for you.</p>}>{items => <div className="rows">{items.map(item => <article key={item.id}><details className="disclosure"><summary>{item.prompt}</summary><Answer content={item.solution_deck?.explanation || item.answer} /></details><small>{when(item.created_at)}</small></article>)}</div>}</Loaded><More list={list} /></Panel>;
}

function Circles() {
  const { user } = useSession();
  const rooms = useData<any[]>(user && '/communities/rooms');
  const [picked, setPicked] = useState('');
  const room = rooms.data?.find(item => item.id === picked) || rooms.data?.[0];
  if (!user) return <SignInFirst title="Join a study circle">Circles are grouped by age, so you need an account to take part.</SignInFirst>;
  return <Loaded<any[]> from={rooms} empty={<Panel><Empty title="No circles for your age group yet">Try a community instead.</Empty></Panel>}>{list => <div className="split reverse">
    <Panel title={room.name} note={room.topic}><div className="form"><Field label="Circle"><select value={room.id} onChange={event => setPicked(event.target.value)}>{list.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field><p className="quote">{room.prompt}</p></div></Panel>
    <Chat key={room.id} label={`Messages in ${room.name}`} path={`/communities/rooms/${room.id}/messages`} topic={`circle:${room.id}`} type="curiosity_message" maxLength={1000} placeholder="Share a thought" />
  </div>}</Loaded>;
}
