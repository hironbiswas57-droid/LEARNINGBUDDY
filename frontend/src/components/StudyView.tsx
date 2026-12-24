import { useState } from 'react';
import { wrap } from '../lib/text';

const SHAPES: Record<string, string> = {
  process: 'M18 40h28v28H18zM86 40h28v28H86zM154 40h28v28h-28zM46 54h38M114 54h38M78 48l7 6-7 6M146 48l7 6-7 6',
  cycle: 'M100 20a34 34 0 1 1-24 10M70 38l5-9 9 5M100 14a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM134 48a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM100 82a6 6 0 1 0 0 12 6 6 0 0 0 0-12z',
  equation: 'M30 54h30M45 39v30M84 44h34M84 64h34M140 54h30M155 39v30',
  compare: 'M82 24a30 30 0 1 0 0 60 30 30 0 0 0 0-60zM118 24a30 30 0 1 0 0 60 30 30 0 0 0 0-60z',
  system: 'M100 40a14 14 0 1 0 0 28 14 14 0 0 0 0-28zM88 46L56 30M112 46l32-16M88 62L56 78M112 62l32 16M48 18a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM152 18a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM48 74a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM152 74a8 8 0 1 0 0 16 8 8 0 0 0 0-16z',
  timeline: 'M20 54h160M44 54V32M82 54v22M120 54V32M158 54v22M44 50v8M82 50v8M120 50v8M158 50v8',
};
export const DiagramShape = ({ shape }: { shape: string }) => <svg className="shape" viewBox="0 0 200 108" aria-hidden="true"><path d={SHAPES[shape] || SHAPES.process} /></svg>;

export function StudyView({ type, value }: { type: string; value: any }) {
  if (value?.kind === 'academic_illustration') return <Diagram value={value} />;
  if (type === 'mind_map' && value.branches) return <div className="mind"><h2>{value.root}</h2><ul>{value.branches.map(branch => <li key={branch.label}><h3>{branch.label}</h3>{branch.children.map(text => <p key={text}>{text}</p>)}</li>)}</ul></div>;
  if (type === 'flashcards') return <Cards cards={Array.isArray(value) ? value : value.cards || []} />;
  if (type === 'summary' && value.points) return <div className="stack prose"><h2>{value.title}</h2><ul className="bullets">{value.points.map(point => <li key={point}>{point}</li>)}</ul><ul className="tags">{value.key_terms.map(term => <li className="tag" key={term}>{term}</li>)}</ul><p className="hint">{value.check_yourself}</p></div>;
  if (type === 'knowledge_graph' && value.nodes) return <Links value={value} />;
  if (value.ideas) return <div className="stack prose"><h2>{value.challenge}</h2><ol className="steps">{value.ideas.map((idea, index) => <li key={index}>{idea}</li>)}</ol></div>;
  return <div className="stack prose"><h2>{value.topic || 'Saved view'}</h2>{value.steps && <ol className="steps">{value.steps.map(step => <li key={step}>{step}</li>)}</ol>}</div>;
}

function Cards({ cards }: { cards: { front: string; back: string }[] }) {
  const [at, setAt] = useState(0);
  const [turned, setTurned] = useState(false);
  const card = cards[at];
  if (!card) return <p>Add notes to make flashcards.</p>;
  const move = (step: number) => { setAt((at + step + cards.length) % cards.length); setTurned(false); };
  return <div className="cards"><button type="button" className={`flashcard ${turned ? 'turned' : ''}`} onClick={() => setTurned(!turned)}><small>{turned ? 'Answer' : 'Question'}</small><span>{turned ? card.back : card.front}</span><small>{turned ? 'Press to see the question' : 'Say it aloud, then press to check'}</small></button><div className="row"><button type="button" className="button quiet" onClick={() => move(-1)} disabled={cards.length < 2}>Back</button><span>Card {at + 1} of {cards.length}</span><button type="button" className="button" onClick={() => move(1)} disabled={cards.length < 2}>Next card</button></div></div>;
}

function Links({ value }: { value: any }) {
  const around = value.nodes.slice(1);
  const [picked, setPicked] = useState(around[0]?.id);
  const place = (index: number) => { const angle = (index / around.length) * 2 * Math.PI - Math.PI / 2; return { x: 400 + Math.cos(angle) * 290, y: 210 + Math.sin(angle) * 160 }; };
  const edge = value.edges.find(item => item.to === picked);
  return <div className="stack"><h2>{value.nodes[0]?.label}</h2><div className="scroll-x"><svg className="links" viewBox="0 0 800 420" role="group" aria-label={`Ideas linked to ${value.nodes[0]?.label}`}>
    {around.map((node, index) => { const { x, y } = place(index); return <line key={node.id} x1="400" y1="210" x2={x} y2={y} className={node.id === picked ? 'on' : ''} />; })}
    <circle cx="400" cy="210" r="62" className="centre" /><text x="400" y="210" className="centre-text">{wrap(value.nodes[0]?.label || '', 13).slice(0, 4).map((line, row, all) => <tspan key={row} x="400" dy={row ? 19 : -(all.length - 1) * 9.5 + 5}>{line}</tspan>)}</text>
    {around.map((node, index) => { const { x, y } = place(index); return <g key={node.id} role="button" tabIndex={0} aria-pressed={node.id === picked} className={node.id === picked ? 'on' : ''} onClick={() => setPicked(node.id)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setPicked(node.id); } }}><rect x={x - 78} y={y - 22} width="156" height="44" rx="6" /><text x={x} y={y + 5}>{node.label}</text></g>; })}
  </svg></div>{edge?.label && <p className="quote prose">{edge.label}</p>}</div>;
}

function Diagram({ value }: { value: any }) {
  const nodes = value.nodes || [];
  const width = Math.max(600, ...nodes.map(node => node.x + node.width + 20));
  return <figure className="stack"><h2>{value.title}</h2><div className="scroll-x" tabIndex={0} role="group" aria-label="Diagram"><svg className="diagram" style={{ minWidth: Math.min(width, 900) }} viewBox={`0 0 ${width} 300`} role="img" aria-label={`Diagram of ${value.title}: ${nodes.map(node => node.label).join('; ')}`}>
    <defs><marker id="arrow" markerUnits="userSpaceOnUse" markerWidth="12" markerHeight="12" viewBox="0 0 10 10" refX="8" refY="5" orient="auto"><path d="M0 0l10 5-10 5z" /></marker></defs>
    {(value.edges || []).map(edge => { const from = nodes.find(node => node.id === edge.from); const to = nodes.find(node => node.id === edge.to); return from && to && <g key={edge.from + edge.to}><path markerEnd="url(#arrow)" d={`M${from.x + from.width} ${from.y + from.height / 2}L${to.x - 9} ${to.y + to.height / 2}`} /><text className="edge" x={(from.x + from.width + to.x) / 2} y={from.y - 10}>{edge.label}</text></g>; })}
    {nodes.map(node => <g key={node.id}><rect x={node.x} y={node.y} width={node.width} height={node.height} rx="6" /><text x={node.x + 14} y={node.y + 30}>{wrap(node.label, 24).slice(0, 6).map((line, row) => <tspan key={row} x={node.x + 14} dy={row ? 18 : 0}>{line}</tspan>)}</text></g>)}
  </svg></div><figcaption className="muted">{value.note} Built from: {value.source_label}.</figcaption></figure>;
}
