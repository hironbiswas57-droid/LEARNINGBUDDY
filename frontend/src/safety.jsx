import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { api, post } from './api';
import './safety.css';

const CATEGORIES = [
  ['harassment', 'Bullying or harassment'], ['hate', 'Hate or discrimination'], ['sexual_content', 'Sexual content'],
  ['threat', 'Threats or violence'], ['self_harm', 'Someone may hurt themselves'], ['child_safety', 'A young person may be at risk'],
  ['personal_information', 'Shares private details'], ['spam', 'Spam or a scam'], ['other', 'Something else'],
];
const LABELS = { post: 'post', comment: 'comment', chat: 'message', direct_message: 'message', profile: 'profile', file: 'file', room: 'study room', curiosity_message: 'message' };

function Dialog({ label, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => { const dialog = ref.current; dialog.showModal(); return () => dialog.close(); }, []);
  // Rendered at the page root so the styles of the surrounding card do not apply.
  return createPortal(<dialog ref={ref} className="safety-dialog" aria-label={label} onCancel={event => { event.preventDefault(); onClose(); }} onMouseDown={event => event.target === ref.current && onClose()}><div>{children}</div></dialog>, document.body);
}

function ReportDialog({ type, id, owner, notify, onClose, onChanged }) {
  const [category, setCategory] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  async function submit(event) {
    event.preventDefault(); setBusy(true);
    try { await post('/reports', { target_type: type, target_id: id, category, reason }); setDone(true); }
    catch (error) { notify(error.message); }
    finally { setBusy(false); }
  }
  async function block() {
    try { await post('/blocks', { user_id: owner.id }); notify(`You blocked ${owner.name}.`); onClose(); onChanged?.(); }
    catch (error) { notify(error.message); }
  }
  function close() { onClose(); if (done) onChanged?.(); }
  return <Dialog label={`Report this ${LABELS[type]}`} onClose={close}>{done
    ? <div className="safety-form"><h2>Thank you. A moderator will look at this.</h2><p>We will not tell {owner?.name || 'the other person'} who reported it.</p><p>If anyone is in danger right now, contact local emergency services or an adult you trust.</p><div className="safety-actions">{owner && <button type="button" className="danger-button" onClick={block}>Block {owner.name}</button>}<button type="button" className="secondary-button" onClick={close}>Done</button></div></div>
    : <form className="safety-form" onSubmit={submit}><h2>Report this {LABELS[type]}</h2><fieldset><legend>What is wrong?</legend>{CATEGORIES.map(([value, label]) => <label key={value}><input type="radio" name="category" value={value} checked={category === value} onChange={() => setCategory(value)} required /> {label}</label>)}</fieldset><label className="safety-reason">Anything else we should know?<textarea value={reason} onChange={event => setReason(event.target.value)} maxLength={500} rows={3} required={category === 'other'} /></label><div className="safety-actions"><button className="primary-button" disabled={busy || !category}>{busy ? 'Sending…' : 'Send report'}</button><button type="button" className="secondary-button" onClick={close}>Cancel</button></div></form>}
  </Dialog>;
}

export function ReportButton({ type, id, owner, user, notify, onChanged }) {
  const [open, setOpen] = useState(false);
  if (!id || owner?.id === user?.id) return null;
  return <><button type="button" className="report-link" onClick={() => setOpen(true)} aria-label={`Report this ${LABELS[type]}${owner?.name ? ` from ${owner.name}` : ''}`}>Report</button>{open && <ReportDialog type={type} id={id} owner={owner} notify={notify} onClose={() => setOpen(false)} onChanged={onChanged} />}</>;
}

export function BlockButton({ person, notify, onChanged }) {
  const [asking, setAsking] = useState(false);
  async function block() {
    try { await post('/blocks', { user_id: person.id }); notify(`You blocked ${person.display_name}.`); setAsking(false); onChanged?.(); }
    catch (error) { notify(error.message); }
  }
  return <><button type="button" className="secondary-button" onClick={() => setAsking(true)}>Block</button>{asking && <Dialog label={`Block ${person.display_name}`} onClose={() => setAsking(false)}><div className="safety-form"><h2>Block {person.display_name}?</h2><p>You will not see each other’s posts, messages, or study rooms. They are not told.</p><div className="safety-actions"><button type="button" className="danger-button" onClick={block}>Block</button><button type="button" className="secondary-button" onClick={() => setAsking(false)}>Cancel</button></div></div></Dialog>}</>;
}

export function BlockedPeople({ notify, version, onChanged }) {
  const [people, setPeople] = useState([]);
  const load = () => api('/blocks').then(setPeople).catch(error => notify(error.message));
  useEffect(() => { load(); }, [version]);
  async function unblock(person) {
    try { await api(`/blocks/${person.id}`, { method: 'DELETE' }); await load(); onChanged?.(); }
    catch (error) { notify(error.message); }
  }
  if (!people.length) return null;
  return <details className="community-profile-edit"><summary>People you blocked · {people.length}</summary><ul className="blocked-people">{people.map(person => <li key={person.id}><span>{person.display_name}</span><button type="button" className="small-button" onClick={() => unblock(person)}>Unblock</button></li>)}</ul></details>;
}

export function AccountNotices({ user, notify, onUser }) {
  const [notices, setNotices] = useState([]);
  const [age, setAge] = useState('');
  useEffect(() => { api('/notices').then(setNotices).catch(() => {}); }, [user.id]);
  async function confirm(event) {
    event.preventDefault();
    try { onUser(await post('/auth/age-group', { age_bracket: age })); notify('Age group confirmed.'); }
    catch (error) { notify(error.message); }
  }
  async function dismiss(notice) {
    setNotices(rows => rows.filter(row => row.id !== notice.id));
    try { await post(`/notices/${notice.id}/read`); } catch (error) { notify(error.message); }
  }
  return <>
    {user.age_confirmed === false && <form className="account-notice" onSubmit={confirm}><div><b>Confirm your age group to join communities and study rooms</b><p>We use it to keep teen and adult spaces separate. You can only set this once.</p></div><select aria-label="Your age group" value={age} onChange={event => setAge(event.target.value)} required><option value="" disabled>Choose…</option><option value="teen">13 to 17</option><option value="adult">18 or older</option></select><button className="primary-button">Confirm</button></form>}
    {notices.map(notice => <div className="account-notice" role="status" key={notice.id}><div><b>{notice.title}</b><p>{notice.body}</p></div><button type="button" className="secondary-button" onClick={() => dismiss(notice)}>Got it</button></div>)}
  </>;
}

const ACTIONS = [['hide', 'Hide content'], ['restore', 'Show content'], ['warn', 'Send a warning'], ['suspend', 'Suspend from community'], ['unsuspend', 'Lift suspension'], ['dismiss', 'Dismiss report']];

function ReportCard({ item, notify, onDone }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const available = ACTIONS.filter(([action]) => ({ hide: item.visibility !== 'hidden', restore: item.visibility !== 'visible', suspend: !item.owner_suspended, unsuspend: item.owner_suspended, dismiss: item.status === 'open' })[action] ?? true);
  async function act(action) {
    setBusy(true);
    try { await post(`/moderation/reports/${item.id}/actions`, { action, note }); notify('Decision saved.'); await onDone(); }
    catch (error) { notify(error.message); }
    finally { setBusy(false); }
  }
  return <article className={`report-card ${item.urgent ? 'urgent' : ''}`}><header><b>{item.urgent && 'Urgent · '}{CATEGORIES.find(([value]) => value === item.category)?.[1]}</b><small>{LABELS[item.target_type]} by {item.owner_name || 'a deleted account'} ({item.owner_age_group}) · {item.report_count} {item.report_count === 1 ? 'report' : 'reports'} · {item.visibility.replace('_', ' ')} · {new Date(item.created_at + 'Z').toLocaleString()}</small></header><blockquote>{item.snapshot || 'No text was attached.'}</blockquote>{item.reason && <p><b>Reporter’s note:</b> {item.reason}</p>}<label className="safety-reason">Note for the log<input value={note} onChange={event => setNote(event.target.value)} maxLength={500} /></label><div className="safety-actions">{available.map(([action, label]) => <button type="button" key={action} disabled={busy} className={['hide', 'suspend'].includes(action) ? 'danger-button' : 'secondary-button'} onClick={() => act(action)}>{label}</button>)}</div></article>;
}

export function SafetyDesk({ user, notify }) {
  const [tab, setTab] = useState('open');
  const [rows, setRows] = useState(null);
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('MODERATOR');
  const load = () => api(tab === 'log' ? '/moderation/audit-log' : `/moderation/reports?status=${tab}`).then(setRows).catch(error => { setRows([]); notify(error.message); });
  useEffect(() => { setRows(null); load(); }, [tab]);
  async function changeRole(event) {
    event.preventDefault();
    try { const result = await post('/admin/roles', { email, role }); setEmail(''); notify(`${result.display_name} is now ${result.role.toLowerCase()}.`); }
    catch (error) { notify(error.message); }
  }
  const tabs = [['open', 'To review'], ['resolved', 'Resolved'], ['dismissed', 'Dismissed'], ['log', 'Decision log']];
  return <div className="page-stack"><div className="page-heading"><div><span className="eyebrow-chip">MODERATION</span><h1>Safety desk</h1><p>Reports about a young person’s safety, threats, self-harm, or sexual content come first and stay hidden until you decide.</p></div></div>
    <div className="training-review-tabs">{tabs.map(([key, label]) => <button key={key} className={tab === key ? 'active' : ''} aria-pressed={tab === key} onClick={() => { setRows(null); setTab(key); }}>{label}</button>)}</div>
    {rows === null ? <p role="status">Loading…</p> : !rows.length ? <div className="empty-state"><p>Nothing here right now.</p></div>
      : tab === 'log' ? <ul className="audit-log">{rows.map(row => <li key={row.id}><b>{row.actor || 'System'}</b> {row.action.replace('moderation.', '').replace('role.changed', 'changed a role')} · {row.resource_type.replace('_', ' ')}{row.detail && ` · ${row.detail}`}<small>{new Date(row.created_at + 'Z').toLocaleString()}</small></li>)}</ul>
        : rows.map(item => <ReportCard key={item.id} item={item} notify={notify} onDone={load} />)}
    {user.role === 'ADMIN' && <form className="account-notice" onSubmit={changeRole}><div><b>Change someone’s role</b><p>Moderators need a confirmed adult account.</p></div><input type="email" aria-label="Account email" placeholder="Account email" value={email} onChange={event => setEmail(event.target.value)} required /><select aria-label="Role" value={role} onChange={event => setRole(event.target.value)}><option value="MODERATOR">Moderator</option><option value="LEARNER">Learner</option><option value="ADMIN">Admin</option></select><button className="primary-button">Save role</button></form>}
  </div>;
}
