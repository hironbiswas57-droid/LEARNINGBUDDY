import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { getFile, post, remove, sendFile } from '../api/client';
import { useAction, useAll, useData } from '../api/queries';
import { useSession } from '../app/session';
import { Confirm } from '../components/Dialog';
import { Cover, Empty, Field, Loaded, Panel, SignInFirst, STAY, reveal } from '../components/ui';
import { count, when, words } from '../lib/format';
import { download, size } from '../lib/files';
import { notify } from '../lib/notify';

const LIMIT = 8_000_000;

export default function Notes() {
  const { user } = useSession();
  return <><Cover title="My PDFs">A private shelf for lecture notes and handouts. Search them with the study assistant.</Cover>{user ? <Shelf /> : <SignInFirst title="Keep your PDFs in one place">Only you can see what you upload.</SignInFirst>}</>;
}

function Shelf() {
  const { id } = useParams();
  const docs = useAll('/documents');
  const [search, setSearch] = useState('');
  const visible = (docs.data || []).filter(doc => [doc.title, doc.subject].some(value => String(value || '').toLowerCase().includes(search.trim().toLowerCase())));
  const picked = docs.data?.find(item => item.id === id);
  // On a phone the PDF opens below the shelf, so bring it into view. A link to it does the same.
  const place = useRef<HTMLDivElement>(null);
  const shown = picked?.id;
  useEffect(() => { if (shown) reveal(place.current); }, [shown]);
  return <div className="split reverse">
    <div className="stack"><Panel title="On your shelf"><Field label="Find a PDF"><input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Title or subject" /></Field><Loaded<any[]> from={docs} empty={<Empty title="Your shelf is empty">Add a PDF below to get started.</Empty>}>{() => visible.length ? <ul>{visible.map(doc => <li key={doc.id}><Link className="row-button" to={`/notes/${doc.id}`} {...STAY} aria-current={doc.id === id ? 'true' : undefined}><strong>{doc.title}</strong><small>{[doc.subject, count(doc.page_count, 'page'), size(doc.byte_size)].filter(Boolean).join(', ')}</small></Link></li>)}</ul> : <Empty title="No matching PDFs" action={<button type="button" className="button quiet" onClick={() => setSearch('')}>Clear search</button>}>Try a different title or subject.</Empty>}</Loaded></Panel><Upload /></div>
    {picked ? <div ref={place}><Document key={picked.id} doc={picked} /></div> : <Panel><Empty title={id && docs.data ? 'We could not find that PDF' : 'Choose a PDF'}>Open one to write about it in your own words. That is how reading turns into remembering.</Empty></Panel>}
  </div>;
}

function Upload() {
  const go = useNavigate();
  const [title, setTitle] = useState('');
  const [subject, setSubject] = useState('');
  const [share, setShare] = useState(false);
  const add = useAction((file: File) => sendFile('/documents', file, { title: title || file.name.replace(/\.pdf$/i, ''), subject, ...(subject ? { tags: subject } : {}), contribute_for_refinement: share, rights_confirmed: share }), {
    refresh: ['/documents'], done: doc => `Added. ${count(doc.page_count, 'page')} can now be searched.`, onDone: doc => { setTitle(''); setSubject(''); setShare(false); go(`/notes/${doc.id}`, STAY); },
  });
  function choose(event) {
    const file: File | undefined = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    if (file.type !== 'application/pdf' || file.size > LIMIT) notify('Choose a PDF that is 8 MB or smaller.', 'problem');
    else add.run(file);
  }
  return <Panel title="Add a PDF"><div className="form">
    <Field label="Title" hint="The file name is used if you leave this empty."><input value={title} onChange={event => setTitle(event.target.value)} maxLength={180} /></Field>
    <Field label="Subject"><input value={subject} onChange={event => setSubject(event.target.value)} maxLength={80} /></Field>
    <details className="disclosure"><summary>Share it to improve LearnMate (optional)</summary><label className="check"><input type="checkbox" checked={share} onChange={event => setShare(event.target.checked)} /><span>Share this PDF and what I write about it<small>I have permission to share it, and it holds no personal details. A reviewer reads it first. I can take it back at any time.</small></span></label></details>
    <label className={`button upload ${add.busy ? 'busy' : ''}`}>{add.busy ? 'Reading your PDF…' : 'Choose a PDF'}<input type="file" accept="application/pdf" onChange={choose} disabled={add.busy} /></label>
    <small>Up to 8 MB and 250 pages.</small>
  </div></Panel>;
}

function Document({ doc }: { doc: any }) {
  const go = useNavigate();
  const path = `/documents/${doc.id}` as const;
  const insights = useData(`${path}/insights`);
  const [prompt, setPrompt] = useState('');
  const [text, setText] = useState('');
  const [asking, setAsking] = useState(false);
  const shared = ['pending_review', 'approved_for_retrieval'].includes(doc.contribution_status);
  const write = useAction((response: string, question: string) => post(`${path}/responses`, { response, prompt: question }), { done: result => result.refinement_candidate ? 'Saved. It will also go to a reviewer, because you share this PDF.' : 'Saved.', refresh: [path], undo: (response, question) => { setText(now => now || response); setPrompt(now => now || question); } });
  const open = useAction(() => getFile(`${path}/file`), { onDone: file => download(`${doc.title}.pdf`, file, 'application/pdf') });
  const drop = useAction(() => remove(path), { done: 'PDF deleted.', refresh: ['/documents'], onDone: () => go('/notes') });
  const withdraw = useAction(() => remove(`/ai/training/contributions/${doc.contribution_id}`), { done: 'You are no longer sharing this PDF.', refresh: ['/documents'] });
  return <div className="stack">
    <Panel title={doc.title} note={`Added ${when(doc.created_at)}`} action={<div className="row"><button type="button" className="button quiet small" disabled={open.busy} onClick={() => open.run()}>Download</button><button type="button" className="button danger small" onClick={() => setAsking(true)}>Delete</button></div>}>
      {doc.contribution_id && doc.contribution_status !== 'revoked' && <div className="hint item"><p>You share this PDF. Status: {words(doc.contribution_status).toLowerCase()}.</p><button type="button" className="button quiet small" disabled={withdraw.busy} onClick={() => withdraw.run()}>Stop sharing</button></div>}
      <form className="form" onSubmit={event => { event.preventDefault(); if (write.busy) return; write.run(text, prompt); setText(''); setPrompt(''); }}><Field label="A question this PDF answers"><input value={prompt} onChange={event => setPrompt(event.target.value)} required={shared} maxLength={500} /></Field><Field label="In your own words"><textarea value={text} onChange={event => setText(event.target.value)} maxLength={8000} required /></Field><div><button className="button" disabled={write.busy}>Save</button></div></form>
    </Panel>
    <Panel title="What you have written"><Loaded<any> from={insights}>{value => <div className="stack">
      {value.recurring_terms?.length > 0 && <div><h3>Words you keep using</h3><ul className="tags">{value.recurring_terms.map(item => <li className="tag" key={item.term}>{item.term} ({item.count})</li>)}</ul></div>}
      {value.responses?.length ? <ul className="rows">{value.responses.map((item, index) => <li key={item.id || index}><p className="prose">{item.response}</p><small>{when(item.created_at)}</small></li>)}</ul> : <p className="muted">Nothing yet. One honest paragraph is a good start.</p>}
    </div>}</Loaded></Panel>
    {asking && <Confirm title="Delete this PDF?" action="Delete" busy={drop.busy} onConfirm={() => drop.run()} onClose={() => setAsking(false)}><p>“{doc.title}” and everything you wrote about it will be gone for good.</p></Confirm>}
  </div>;
}
