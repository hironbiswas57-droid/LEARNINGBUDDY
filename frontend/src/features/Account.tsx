import { useState } from 'react';
import { useNavigate } from 'react-router';
import { get, patch, post, remove } from '../api/client';
import { useAction, useData } from '../api/queries';
import { useSession, useUser } from '../app/session';
import { BlockedPeople } from '../components/safety';
import { Dialog } from '../components/Dialog';
import { Cover, Field, Loaded, Panel, SignInFirst } from '../components/ui';
import { count, words } from '../lib/format';
import { download } from '../lib/files';

const LEVELS = ['Middle school', 'High school', 'College', 'University', 'Working', 'Learning for myself'];
const PACES = ['Gentle', 'Steady', 'Fast'];
const withCurrent = (options: string[], value: string) => options.includes(value) || !value ? options : [value, ...options];

export default function Account() {
  const { user } = useSession();
  return <><Cover title="Account">Your profile, password and data.</Cover>{user ? <Settings /> : <SignInFirst title="Sign in to see your account">You can look around LearnMate without one.</SignInFirst>}</>;
}

function Settings() {
  const profile = useData('/learners/me');
  const community = useData('/community/profile');
  const overview = useData('/analytics/overview');
  return <div className="split">
    <div className="stack">
      <Panel title="Profile"><Loaded<any> from={profile}>{value => <ProfileForm key={value.user_id} profile={value} />}</Loaded></Panel>
      <Panel title="In communities" note={community.data && `People can mention you as @${community.data.handle}.`}><Loaded<any> from={community}>{value => <BioForm bio={value.bio || ''} />}</Loaded></Panel>
      <Panel title="Change password"><PasswordForm /></Panel>
    </div>
    <div className="stack">
      <Panel title="Your progress"><Loaded<any> from={overview}>{value => <div className="stack tight"><p>{count(value.xp, 'learning point')}, {count(value.study_sessions_week, 'study round')} this week.</p>{value.badges.length > 0 && <ul className="tags">{value.badges.map(badge => <li className="tag good" key={badge.badge_key}>{words(badge.badge_key)}</li>)}</ul>}</div>}</Loaded></Panel>
      <Panel title="Blocked people"><BlockedPeople /></Panel>
      <Panel title="Your data"><YourData /></Panel>
    </div>
  </div>;
}

function ProfileForm({ profile }: { profile: any }) {
  const { user, update } = useSession();
  const [draft, setDraft] = useState({ display_name: profile.display_name, education_level: profile.education_level, learning_pace: profile.learning_pace, daily_target_minutes: String(profile.daily_target_minutes), interests: profile.interests.join(', ') });
  const save = useAction(() => patch('/learners/me', { ...draft, daily_target_minutes: Number(draft.daily_target_minutes), interests: draft.interests.split(',').map(item => item.trim()).filter(Boolean) } as any), {
    done: 'Profile saved.', refresh: ['/learners', '/analytics', '/community'], onDone: (value: any) => update({ ...user!, display_name: value.display_name }),
  });
  const change = (name: keyof typeof draft) => event => setDraft(value => ({ ...value, [name]: event.target.value }));
  return <form className="form" onSubmit={event => { event.preventDefault(); save.run(); }}>
    <Field label="Name"><input value={draft.display_name} onChange={change('display_name')} maxLength={100} autoComplete="name" required /></Field>
    <p className="muted">Email: {profile.email}</p>
    <div className="fields"><Field label="Where you are studying"><select value={draft.education_level} onChange={change('education_level')}>{withCurrent(LEVELS, draft.education_level).map(item => <option key={item}>{item}</option>)}</select></Field><Field label="Pace"><select value={draft.learning_pace} onChange={change('learning_pace')}>{withCurrent(PACES, draft.learning_pace).map(item => <option key={item}>{item}</option>)}</select></Field></div>
    <Field label="Daily aim, in minutes"><input type="number" min={5} max={480} value={draft.daily_target_minutes} onChange={change('daily_target_minutes')} required /></Field>
    <Field label="Interests" hint="Separate them with commas."><input value={draft.interests} onChange={change('interests')} maxLength={500} /></Field>
    <div><button className="button" disabled={save.busy}>Save profile</button></div>
  </form>;
}

function BioForm({ bio }: { bio: string }) {
  const [text, setText] = useState(bio);
  const save = useAction(() => patch('/community/profile', { bio: text }), { done: 'Introduction saved.', refresh: ['/community'] });
  return <form className="form" onSubmit={event => { event.preventDefault(); save.run(); }}><Field label="A short introduction" hint="Leave out your school, phone number and social accounts."><textarea value={text} onChange={event => setText(event.target.value)} maxLength={500} rows={3} /></Field><div><button className="button" disabled={save.busy}>Save introduction</button></div></form>;
}

function PasswordForm() {
  const change = useAction((form: HTMLFormElement) => { const values = Object.fromEntries(new FormData(form)) as Record<string, string>; return post('/auth/change-password', { current_password: values.current_password, new_password: values.new_password }); }, { done: 'Password changed. Other devices are signed out.', onDone: (_, form) => form.reset() });
  return <form className="form" onSubmit={event => { event.preventDefault(); change.run(event.currentTarget); }}><Field label="Current password"><input name="current_password" type="password" autoComplete="current-password" required /></Field><Field label="New password" hint="At least 10 characters."><input name="new_password" type="password" minLength={10} autoComplete="new-password" required /></Field><div><button className="button" disabled={change.busy}>Change password</button></div></form>;
}

function YourData() {
  const user = useUser();
  const { forget } = useSession();
  const go = useNavigate();
  const [asking, setAsking] = useState(false);
  const [password, setPassword] = useState('');
  const save = useAction(() => get('/account/export'), { onDone: data => download('learnmate-my-data.json', JSON.stringify(data, null, 2), 'application/json') });
  const erase = useAction(() => remove('/account', { password }), { done: 'Your account is deleted.', onDone: () => { forget(); go('/'); } });
  return <div className="stack tight"><p className="muted">Download everything LearnMate holds about you, or delete your account.</p><div className="row"><button type="button" className="button quiet" disabled={save.busy} onClick={() => save.run()}>{save.busy ? 'Preparing…' : 'Download my data'}</button><button type="button" className="button danger" onClick={() => setAsking(true)}>Delete account</button></div>
    {asking && <Dialog title="Delete your account?" onClose={() => setAsking(false)}><form className="form" onSubmit={event => { event.preventDefault(); erase.run(); }}><p>This removes {user.display_name}’s profile, notes, PDFs, questions and messages. It cannot be undone.</p><Field label="Your password"><input type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required /></Field><div className="row"><button className="button danger" disabled={erase.busy}>Delete my account</button><button type="button" className="button quiet" onClick={() => setAsking(false)}>Keep it</button></div></form></Dialog>}
  </div>;
}
