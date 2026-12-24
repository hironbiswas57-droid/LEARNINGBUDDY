import { useState, type ReactNode } from 'react';
import { get, patch, post } from '../api/client';
import { useAction, useData, usePages } from '../api/queries';
import { isStaff, useSession, useUser } from '../app/session';
import { CATEGORIES, SOCIAL, TARGETS } from '../components/safety';
import { Cover, Empty, Field, Loaded, More, Panel, Tabs } from '../components/ui';
import { count, dateAndTime, words } from '../lib/format';
import { download } from '../lib/files';

function StaffOnly({ admin, children }: { admin?: boolean; children: ReactNode }) {
  const { user } = useSession();
  return isStaff(user) && (!admin || user!.role === 'ADMIN') ? <>{children}</> : <><Cover title="Staff only" /><Panel><Empty title="This page is for LearnMate staff">If you should have access, ask an admin to change your role.</Empty></Panel></>;
}

const ACTIONS = [['hide', 'Hide content'], ['restore', 'Show content'], ['warn', 'Send a warning'], ['suspend', 'Suspend from communities'], ['unsuspend', 'Lift suspension'], ['dismiss', 'Dismiss report']] as const;
export function SafetyDesk() { return <StaffOnly><Desk /></StaffOnly>; }
function Desk() {
  const user = useUser();
  const [tab, setTab] = useState<'open' | 'resolved' | 'dismissed' | 'log'>('open');
  const list = usePages(tab === 'log' ? '/moderation/audit-log' : `/moderation/reports?status=${tab}`);
  return <><Cover title="Safety desk">Reports about threats, self-harm, sexual content or a young person’s safety come first. That content stays hidden until you decide.</Cover>
    <Tabs label="Reports to show" value={tab} onChange={setTab} options={[['open', 'To review'], ['resolved', 'Resolved'], ['dismissed', 'Dismissed'], ['log', 'Decision log']]} />
    <Panel><Loaded<any[]> from={list} empty={<Empty title="Nothing here right now" />}>{rows => tab === 'log'
      ? <ul className="rows">{rows.map(row => <li key={row.id}><strong>{row.actor || 'System'}</strong>: {words(row.action.replace('moderation.', '').replace('role.changed', 'changed a role')).toLowerCase()}, {words(row.resource_type).toLowerCase()}{row.detail && `. ${row.detail}`}<br /><small>{dateAndTime(row.created_at)}</small></li>)}</ul>
      : <div className="rows">{rows.map(item => <Report key={item.id} item={item} />)}</div>}</Loaded><More list={list} /></Panel>
    {user.role === 'ADMIN' && <Roles />}
  </>;
}

function Report({ item }: { item: any }) {
  const [note, setNote] = useState('');
  const available = ACTIONS.filter(([action]) => ({ hide: item.visibility !== 'hidden', restore: item.visibility !== 'visible', suspend: !item.owner_suspended, unsuspend: !!item.owner_suspended, dismiss: item.status === 'open' } as Record<string, boolean>)[action] ?? true);
  const act = useAction((action: string) => post(`/moderation/reports/${item.id}/actions`, { action, note }), { done: 'Decision saved.', refresh: ['/moderation', ...SOCIAL] });
  return <article className="stack tight report-item"><div className="row">{item.urgent && <span className="tag bad">Urgent</span>}<h2>{CATEGORIES.find(([value]) => value === item.category)?.[1] || words(item.category)}</h2></div>
    <p className="muted">A {TARGETS[item.target_type as keyof typeof TARGETS]} by {item.owner_name || 'a deleted account'} ({item.owner_age_group}). {count(item.report_count, 'report')}, now {words(item.visibility).toLowerCase()}. {dateAndTime(item.created_at)}</p>
    <blockquote className="quote">{item.snapshot || 'No text was attached.'}</blockquote>{item.reason && <p><strong>Reporter’s note:</strong> {item.reason}</p>}
    <Field label="Note for the log"><input value={note} onChange={event => setNote(event.target.value)} maxLength={500} /></Field>
    <div className="row">{available.map(([action, label]) => <button type="button" key={action} disabled={act.busy} className={`button small ${['hide', 'suspend'].includes(action) ? 'danger' : 'quiet'}`} onClick={() => act.run(action)}>{label}</button>)}</div></article>;
}

function Roles() {
  const [draft, setDraft] = useState({ email: '', role: 'MODERATOR' });
  const save = useAction(() => post('/admin/roles', draft), { done: result => `${result.display_name} is now ${result.role.toLowerCase()}.`, onDone: () => setDraft({ ...draft, email: '' }) });
  return <Panel title="Change someone’s role" note="Moderators need a confirmed adult account."><form className="form" onSubmit={event => { event.preventDefault(); save.run(); }}><div className="fields"><Field label="Their email"><input type="email" value={draft.email} onChange={event => setDraft({ ...draft, email: event.target.value })} required /></Field><Field label="Role"><select value={draft.role} onChange={event => setDraft({ ...draft, role: event.target.value })}><option value="MODERATOR">Moderator</option><option value="LEARNER">Learner</option><option value="ADMIN">Admin</option></select></Field></div><div><button className="button" disabled={save.busy}>Save role</button></div></form></Panel>;
}

export function FeedbackInbox() { return <StaffOnly admin><Inbox /></StaffOnly>; }
function Inbox() {
  const list = usePages('/admin/feedback');
  const change = useAction((item: any, status: string) => patch(`/admin/feedback/${item.id}`, { status }), { done: 'Status saved.', refresh: ['/admin/feedback'] });
  return <><Cover title="Feedback inbox">Notes from learners. Guests are never asked for an email.</Cover><Panel><Loaded<any[]> from={list} empty={<Empty title="No feedback yet" />}>{rows => <ul className="rows">{rows.map(item => <li className="stack tight" key={item.id}><div className="row"><strong>{words(item.category)}, {item.rating} out of 5</strong><span className="tag">{words(item.status)}</span></div><p>{item.message}</p><small>{item.display_name || 'Guest'}, by {item.source}, {dateAndTime(item.created_at)}</small><div className="row">{['reviewed', 'planned', 'closed'].filter(status => status !== item.status).map(status => <button type="button" className="button quiet small" key={status} disabled={change.busy} onClick={() => change.run(item, status)}>Mark as {status}</button>)}</div></li>)}</ul>}</Loaded><More list={list} /></Panel></>;
}

export function AiReview() { return <StaffOnly admin><Review /></StaffOnly>; }
function Review() {
  const [tab, setTab] = useState<'sources' | 'examples' | 'order' | 'usage'>('sources');
  const save = useAction(() => get('/admin/ai-training/export'), { done: result => `${count(result.count, 'approved example')} exported.`, onDone: result => download('learnmate-reviewed-examples.jsonl', result.jsonl || '', 'application/jsonl') });
  return <><Cover title="AI review" action={<button type="button" className="button" disabled={save.busy} onClick={() => save.run()}>Download approved examples</button>}>Material that learners chose to share. Check the facts, the rights, and that nobody can be identified.</Cover>
    <Tabs label="What to review" value={tab} onChange={setTab} options={[['sources', 'Shared PDFs'], ['examples', 'Written answers'], ['order', 'Topic order'], ['usage', 'AI use']]} />
    {tab === 'sources' ? <Sources /> : tab === 'examples' ? <Examples /> : tab === 'order' ? <Order /> : <Usage />}
    <small>Approving adds a source or an example for export. It does not retrain a model.</small></>;
}

function Sources() {
  const list = usePages('/admin/ai-training/contributions');
  const [picked, setPicked] = useState('');
  const detail = useData(picked && `/admin/ai-training/contributions/${picked}`);
  const decide = useAction((decision: string) => patch(`/admin/ai-training/contributions/${picked}`, { decision }), { done: 'Decision saved.', refresh: ['/admin/ai-training'], onDone: () => setPicked('') });
  return <div className="split reverse"><Panel title="Waiting"><Loaded<any[]> from={list} empty={<p className="muted">Nothing is waiting for review.</p>}>{rows => <ul>{rows.map(item => <li key={item.id}><button type="button" className="row-button" aria-pressed={picked === item.id} onClick={() => setPicked(item.id)}><strong>{item.title}</strong><small>{item.subject}, {count(item.page_count, 'page')}</small></button></li>)}</ul>}</Loaded><More list={list} /></Panel>
    <Panel>{picked ? <Loaded<any> from={detail}>{value => <div className="stack"><h2>{value.title}</h2><pre className="extract" tabIndex={0}>{value.extracted_text}</pre><div className="row"><button type="button" className="button" disabled={decide.busy} onClick={() => decide.run('approve')}>Approve as a source</button><button type="button" className="button danger" disabled={decide.busy} onClick={() => decide.run('reject')}>Reject</button></div></div>}</Loaded> : <Empty title="Choose a PDF">Read its text before you decide.</Empty>}</Panel></div>;
}

function Examples() {
  const list = usePages('/admin/ai-training/examples');
  const decide = useAction((id: string, decision: string) => patch(`/admin/ai-training/examples/${id}`, { decision }), { done: 'Decision saved.', refresh: ['/admin/ai-training/examples'] });
  return <Panel><Loaded<any[]> from={list} empty={<Empty title="Nothing to review">Written answers appear here once their PDF is approved.</Empty>}>{rows => <ul className="rows">{rows.map(item => <li className="stack tight" key={item.id}><small>{item.subject}, {item.title}</small><h3>{item.prompt}</h3><p>{item.completion}</p><div className="row"><button type="button" className="button small" disabled={decide.busy} onClick={() => decide.run(item.id, 'approve')}>Approve</button><button type="button" className="button danger small" disabled={decide.busy} onClick={() => decide.run(item.id, 'reject')}>Reject</button></div></li>)}</ul>}</Loaded><More list={list} /></Panel>;
}

function Order() {
  const list = usePages('/admin/ai-training/subject-feedback');
  return <Panel><Loaded<any[]> from={list} empty={<Empty title="No feedback on topic order yet" />}>{rows => <ul className="rows">{rows.map(item => <li key={item.message_id}><span className={`tag ${item.helpful ? 'good' : 'warn'}`}>{item.helpful ? 'Useful order' : 'Order needs work'}</span><h3>{item.query_text}</h3><p>{item.subject_plan.subject_order?.join(', then ') || 'No subject was found'}</p>{item.note && <p className="quote">{item.note}</p>}</li>)}</ul>}</Loaded><More list={list} /></Panel>;
}

function Usage() {
  const usage = useData<any[]>('/admin/ai-usage');
  return <Panel title="AI use by day" note="Totals only. Questions are never shown here."><Loaded<any[]> from={usage} empty={<Empty title="No AI requests yet">Totals appear once a provider is connected and used.</Empty>}>{rows => { const columns = Object.keys(rows[0]); return <div className="scroll-x" tabIndex={0} role="group" aria-label="AI use table"><table><thead><tr>{columns.map(name => <th key={name} scope="col">{words(name)}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={index}>{columns.map(name => <td key={name}>{String(row[name] ?? '')}</td>)}</tr>)}</tbody></table></div>; }}</Loaded></Panel>;
}

const PROBLEMS: Record<string, string> = {
  errors: 'Many requests are failing. The list below shows where.', slow: 'Answers are slow for many people.',
  ai: 'Most requests to the AI provider are failing. Check its key and its daily allowance.', storage: 'Changes are not reaching storage. They could be lost if the server restarts.',
};
export function Service() { return <StaffOnly admin><Health /></StaffOnly>; }
function Health() {
  const report = useData<any>('/admin/service');
  return <><Cover title="Service" action={<button type="button" className="button" disabled={report.isFetching} onClick={() => report.refetch()}>Check again</button>}>How LearnMate did in the last hour. Counts start again when the server restarts, and never show who did what.</Cover>
    <Loaded<any> from={report}>{({ hour, storage, problems, ...rest }) => { const gaps: string[] = [
      ...problems.map((name: string) => PROBLEMS[name] || words(name)),
      ...(storage.kept ? [] : ['Permanent storage is not set up. Accounts and study data are lost whenever the server restarts.']),
      ...(rest.ai ? [] : ['No AI provider is connected, so the study assistant cannot answer.']),
      ...(rest.email ? [] : ['Email is not set up, so nobody can reset a forgotten password.']),
      ...(rest.deliveries.failed ? [`${count(rest.deliveries.failed, 'message')} to other services could not be delivered.`] : []),
    ]; return <>
      <Panel title={gaps.length ? 'Needs attention' : 'Everything is working'}>{gaps.length > 0 && <ul className="rows">{gaps.map(text => <li key={text}>{text}</li>)}</ul>}</Panel>
      <Panel title="Last hour"><dl className="facts">
        <div><dt>Requests</dt><dd>{hour.requests}</dd></div><div><dt>Failed</dt><dd>{hour.errors}</dd></div>
        <div><dt>Half finished within</dt><dd>{hour.timed ? `${hour.typical_ms} ms` : 'No data'}</dd></div><div><dt>95% finished within</dt><dd>{hour.timed ? `${hour.slow_ms} ms` : 'No data'}</dd></div>
        <div><dt>AI requests</dt><dd>{hour.ai ? `${hour.ai}, ${hour.ai_failures} failed` : 'None'}</dd></div>
        {storage.copied && <div><dt>Storage writes today</dt><dd>{storage.writes_today.toLocaleString()} of {storage.writes_allowed.toLocaleString()}</dd></div>}
      </dl></Panel>
      {hour.failing_routes.length > 0 && <Panel title="Where requests failed"><ul className="rows">{hour.failing_routes.map((row: any) => <li key={row.route}><code>{row.route}</code> {count(row.errors, 'time')}</li>)}</ul></Panel>}
      {hour.screen_errors.length > 0 && <Panel title="Errors on people’s screens" note="Since the server started."><ul className="rows">{hour.screen_errors.map((row: any) => <li key={row.error + row.screen}>{words(row.screen)}: {row.error}, {count(row.count, 'time')}</li>)}</ul></Panel>}
      <small>Version {rest.version}{rest.commit && `, ${rest.commit.slice(0, 7)}`}. Running since {dateAndTime(rest.started_at)}.</small></>; }}</Loaded></>;
}
