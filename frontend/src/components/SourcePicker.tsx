import { useState } from 'react';
import { get } from '../api/client';
import { useAction, useData } from '../api/queries';
import { SCIENCES } from '../lib/subjects';
import { Field } from './ui';

/** Fills a form from the science library. */
export function SourcePicker({ onLoad }: { onLoad: (item: any) => void }) {
  const [subject, setSubject] = useState('Chemistry');
  const [picked, setPicked] = useState('');
  const { data: items = [] } = useData<any[]>(`/learning/resources?subject=${subject}&limit=100`);
  const chosen = items.some(item => item.id === picked) ? picked : items[0]?.id || '';
  const load = useAction(() => get(`/learning/resources/${chosen}`), { onDone: onLoad });
  return <details className="disclosure"><summary>Start from the science library instead</summary><div className="form"><div className="fields"><Field label="Subject"><select value={subject} onChange={event => setSubject(event.target.value)}>{SCIENCES.map(item => <option key={item}>{item}</option>)}</select></Field><Field label="Topic"><select value={chosen} onChange={event => setPicked(event.target.value)}>{items.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></Field></div><div><button type="button" className="button quiet" disabled={!chosen || load.busy} onClick={() => load.run()}>Use this text</button></div></div></details>;
}
