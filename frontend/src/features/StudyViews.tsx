import { useState } from 'react';
import { post } from '../api/client';
import { useAction, useDebounced, usePages, useSearch } from '../api/queries';
import { useSession } from '../app/session';
import { SourcePicker } from '../components/SourcePicker';
import { Checked, Cover, Empty, Field, Loaded, More, Panel, Tabs, useReveal } from '../components/ui';
import { DiagramShape, StudyView } from '../components/StudyView';
import { makeView, VIEWS, type ViewType } from '../lib/artifacts';
import { query, when } from '../lib/format';

const EXAMPLE = { topic: 'How bridges stay up', notes: 'A bridge carries a load through its deck into beams and supports. Triangles help distribute forces because their shape resists changing under pressure. Engineers test designs against different loads and environmental conditions.' };
const NAMES: Record<string, string> = { ...Object.fromEntries(VIEWS), tool: 'Diagram or ideas' };

export default function StudyViews() {
  const { user } = useSession();
  const [topic, setTopic] = useState(EXAMPLE.topic);
  const [notes, setNotes] = useState(EXAMPLE.notes);
  const [type, setType] = useState<ViewType>('mind_map');
  const [shown, setShown] = useState<{ type: string; content: any; key: string } | null>(null);
  const [view, reveal] = useReveal<HTMLElement>();
  const open = (next: { type: string; content: any; key: string }) => { setShown(next); reveal(); };
  const saved = usePages(user && '/learning/artifacts');
  const keep = { refresh: ['/learning/artifacts'] };
  const make = useAction(async () => {
    const content = makeView(type, topic.trim(), notes.trim());
    open({ type, content, key: `${type}-${Date.now()}` });
    return user ? post('/learning/artifacts', { artifact_type: type, title: topic.trim(), content, source_kind: 'learner_notes' }) : null;
  }, { ...keep, done: () => user ? 'Made and saved.' : 'Made. Sign in if you want to keep it.' });
  const draw = useAction((material?: any) => post('/learning/illustrations/generate', { title: material?.title || topic.trim(), notes: material ? '' : notes, material_id: material?.id || '' }), {
    ...keep, done: result => result.saved ? 'Diagram saved.' : 'Diagram ready. Sign in if you want to keep it.',
    onDone: result => { open({ type: 'tool', content: result.content, key: `diagram-${Date.now()}` }); },
  });
  return <><Cover title="Study views">Paste your notes and look at them a different way.</Cover>
    <div className="split">
      <div className="stack">
        <Panel title="Your notes"><div className="form"><Field label="Topic"><input value={topic} onChange={event => setTopic(event.target.value)} maxLength={180} /></Field><Field label="Notes"><textarea rows={6} value={notes} onChange={event => setNotes(event.target.value)} maxLength={12000} /></Field><SourcePicker onLoad={item => { setTopic(item.title); setNotes(`${item.summary}\n\n${item.explanation}`); }} /></div></Panel>
        <Tabs label="Kind of study view" value={type} options={VIEWS} onChange={setType} />
        <div className="row"><button type="button" className="button" disabled={!topic.trim() || make.busy} onClick={() => make.run()}>Make {({ mind_map: 'a mind map', flashcards: 'flashcards', summary: 'a summary', knowledge_graph: 'a map of links' })[type]}</button><button type="button" className="button quiet" disabled={!topic.trim() || draw.busy} onClick={() => draw.run()}>Draw a diagram</button></div>
      </div>
      <Panel title="Saved views">{user ? <><Loaded<any[]> from={saved} empty={<p className="muted">Anything you make is kept here.</p>}>{list => <ul>{list.map(item => <li key={item.id}><button type="button" className="row-button" onClick={() => open({ type: item.artifact_type, content: typeof item.content === 'string' ? JSON.parse(item.content) : item.content, key: item.id })}><strong>{item.title}</strong><small>{NAMES[item.artifact_type]}, {when(item.created_at)}</small></button></li>)}</ul>}</Loaded><More list={saved} /></> : <p className="muted">Sign in to keep what you make.</p>}</Panel>
    </div>
    <section ref={view} tabIndex={-1} className="desk" aria-label="Your study view" aria-live="polite">{shown ? <StudyView key={shown.key} type={shown.type} value={shown.content} /> : <Empty title="Your study view will appear here">It is built from the words in your notes, so better notes make a better view.</Empty>}</section>
    <Diagrams onOpen={draw.run} busy={draw.busy} />
  </>;
}

function Diagrams({ onOpen, busy }: { onOpen: (item: any) => void; busy: boolean }) {
  const [q, setQ] = useState('');
  const [subject, setSubject] = useState('');
  const [all, setAll] = useState(false);
  const found = useSearch<any[]>(`/learning/illustrations?${query({ q: useDebounced(q), subject, limit: 36 })}`);
  return <Panel title="Diagrams from the science library" note="Choose a concept to draw it as steps."><div className="stack"><div className="filters"><Field label="Search"><input type="search" value={q} onChange={event => setQ(event.target.value)} /></Field><Field label="Subject"><select value={subject} onChange={event => setSubject(event.target.value)}><option value="">All sciences</option><option>Biology</option><option>Chemistry</option><option>Physics</option></select></Field></div>
    <Loaded<any[]> from={found} empty={<Empty title="No diagrams match">Try another topic.</Empty>}>{list => <><ul className="diagrams">{list.slice(0, all ? list.length : 9).map(item => <li key={item.id}><button type="button" className="diagram-card" disabled={busy} onClick={() => onOpen(item)}><DiagramShape shape={item.diagram_style} /><span><strong>{item.title}</strong><small>{item.topic}</small></span></button></li>)}</ul>{list.length > 9 && !all && <div><button type="button" className="button quiet" onClick={() => setAll(true)}>Show all {list.length}</button></div>}</>}</Loaded>
    <div className="row"><Checked status="unverified" /><small>These come from imported lesson data. Check them against your course.</small></div></div></Panel>;
}
