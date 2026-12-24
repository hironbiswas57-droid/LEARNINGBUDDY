import { useState, type FormEvent } from 'react';
import { post, remove, type User } from '../api/client';
import { useAction, useAll, useData, useRefresh } from '../api/queries';
import { useSession } from '../app/session';
import { count } from '../lib/format';
import { Confirm, Dialog } from './Dialog';

export const CATEGORIES = [
  ['harassment', 'Bullying or harassment'], ['hate', 'Hate or discrimination'], ['sexual_content', 'Sexual content'],
  ['threat', 'Threats or violence'], ['self_harm', 'Someone may hurt themselves'], ['child_safety', 'A young person may be at risk'],
  ['personal_information', 'Shares private details'], ['spam', 'Spam or a scam'], ['other', 'Something else'],
] as const;
export const TARGETS = { post: 'post', comment: 'comment', chat: 'message', direct_message: 'message', profile: 'profile', file: 'file', room: 'study room', curiosity_message: 'message' };
export type Target = keyof typeof TARGETS;
type Person = { id: string; name: string };
// Blocking or reporting someone can change every shared space.
export const SOCIAL = ['/communities', '/community', '/live-sessions', '/blocks'];

function ReportDialog({ type, id, owner, onClose }: { type: Target; id: string; owner?: Person; onClose: () => void }) {
  const [category, setCategory] = useState('');
  const [reason, setReason] = useState('');
  const [sent, setSent] = useState(false);
  const refresh = useRefresh();
  const report = useAction(() => post('/reports', { target_type: type, target_id: id, category, reason }), { onDone: () => setSent(true) });
  const block = useAction(() => post('/blocks', { user_id: owner!.id }), { done: `You blocked ${owner?.name}.`, onDone: () => close() });
  // Closing first keeps this dialog on screen until the person has read it, even when the report hides the content behind it.
  function close() { onClose(); if (sent) refresh(...SOCIAL); }
  if (sent) return <Dialog title="Thank you. A moderator will look at this." onClose={close}><p>We will not tell {owner?.name || 'the other person'} who reported it.</p><p>If anyone is in danger right now, contact your local emergency services or an adult you trust.</p><div className="row"><button type="button" className="button" onClick={close}>Done</button>{owner && <button type="button" className="button danger" disabled={block.busy} onClick={() => block.run()}>Block {owner.name}</button>}</div></Dialog>;
  return <Dialog title={`Report this ${TARGETS[type]}`} onClose={close} keep={!!(category || reason)}><form className="form" onSubmit={event => { event.preventDefault(); report.run(); }}>
    <fieldset className="stack tight"><legend>What is wrong?</legend>{CATEGORIES.map(([value, label]) => <label className="check" key={value}><input type="radio" name="category" value={value} checked={category === value} onChange={() => setCategory(value)} required /><span>{label}</span></label>)}</fieldset>
    <label className="field"><span>Anything else we should know?</span><textarea value={reason} onChange={event => setReason(event.target.value)} maxLength={500} rows={3} required={category === 'other'} /></label>
    <div className="row"><button className="button" disabled={report.busy || !category}>{report.busy ? 'Sending…' : 'Send report'}</button><button type="button" className="button quiet" onClick={close}>Cancel</button></div>
  </form></Dialog>;
}

export function ReportButton({ type, id, owner }: { type: Target; id: string; owner?: Person }) {
  const [open, setOpen] = useState(false);
  const { user } = useSession();
  if (!id || !user || owner?.id === user.id) return null;
  return <><button type="button" className="link report" onClick={() => setOpen(true)} aria-label={`Report this ${TARGETS[type]}${owner?.name ? ` from ${owner.name}` : ''}`}>Report</button>{open && <ReportDialog type={type} id={id} owner={owner} onClose={() => setOpen(false)} />}</>;
}

export function BlockButton({ person, onDone }: { person: Person; onDone?: () => void }) {
  const [asking, setAsking] = useState(false);
  const block = useAction(() => post('/blocks', { user_id: person.id }), { done: `You blocked ${person.name}.`, refresh: SOCIAL, onDone: () => { setAsking(false); onDone?.(); } });
  return <><button type="button" className="button quiet" onClick={() => setAsking(true)}>Block</button>{asking && <Confirm title={`Block ${person.name}?`} action="Block" busy={block.busy} onConfirm={() => block.run()} onClose={() => setAsking(false)}><p>You will not see each other’s posts, messages or study rooms. They are not told.</p></Confirm>}</>;
}

export function BlockedPeople() {
  const { data: people = [] } = useAll('/blocks');
  const unblock = useAction((person: any) => remove(`/blocks/${person.id}`), { done: 'Unblocked.', refresh: SOCIAL });
  if (!people.length) return <p className="muted">You have not blocked anyone.</p>;
  return <><p className="muted">{count(people.length, 'person', 'people')} blocked</p><ul className="rows">{people.map(person => <li className="item" key={person.id}><span>{person.display_name}</span><button type="button" className="button quiet small" onClick={() => unblock.run(person)} aria-label={`Unblock ${person.display_name}`}>Unblock</button></li>)}</ul></>;
}

export function AccountNotices() {
  const { user, update } = useSession();
  const [age, setAge] = useState('');
  const { data: notices = [] } = useData<{ id: string; title: string; body: string }[]>('/notices');
  const confirm = useAction(() => post<User>('/auth/age-group', { age_bracket: age }), { done: 'Age group confirmed.', onDone: update, refresh: ['/'] });
  const read = useAction((id: string) => post(`/notices/${id}/read`), { refresh: ['/notices', '/notifications'] });
  return <>
    {user?.age_confirmed === false && <form className="hint item" onSubmit={(event: FormEvent) => { event.preventDefault(); confirm.run(); }}><div><h2>Confirm your age group to join communities and study rooms</h2><p>It keeps teen and adult spaces separate. You can only set it once.</p></div><div className="row"><select aria-label="Your age group" value={age} onChange={event => setAge(event.target.value)} required style={{ width: 'auto' }}><option value="" disabled>Choose…</option><option value="teen">13 to 17</option><option value="adult">18 or older</option></select><button className="button" disabled={confirm.busy}>Confirm</button></div></form>}
    {notices.map(notice => <div className="hint item" role="status" key={notice.id}><div><h2>{notice.title}</h2><p>{notice.body}</p></div><button type="button" className="button quiet" onClick={() => read.run(notice.id)}>Got it</button></div>)}
  </>;
}
