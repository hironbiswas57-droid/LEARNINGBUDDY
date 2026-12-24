import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router';
import { post } from '../api/client';
import { useAction } from '../api/queries';
import { useSession } from '../app/session';
import { Field, useTitle } from '../components/ui';

/** Only addresses inside the workspace, so a crafted link cannot send anyone elsewhere. */
export const safeNext = (value: string | null) => value && /^\/(?![/\\])/.test(value) ? value : '/';
const fields = (event: FormEvent<HTMLFormElement>) => { event.preventDefault(); return Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>; };

function Frame({ title, children }: { title: string; children: ReactNode }) {
  useTitle(title);
  return <main className="auth area-learn"><Link className="brand" to="/"><span className="brand-mark" aria-hidden="true" /><span>LearnMate</span></Link><div className="auth-book"><div className="plate"><h1>{title}</h1><div className="form auth-form">{children}</div></div></div></main>;
}

export function SignIn() { return <Account mode="sign-in" />; }
export function SignUp() { return <Account mode="sign-up" />; }

function Account({ mode }: { mode: 'sign-in' | 'sign-up' }) {
  const joining = mode === 'sign-up';
  const { user, signIn } = useSession();
  const [query] = useSearchParams();
  const [problem, setProblem] = useState('');
  const next = safeNext(query.get('next'));
  const keep = query.get('next') ? `?next=${encodeURIComponent(next)}` : '';
  const enter = useAction((values: Record<string, string>) => post(joining ? '/auth/register' : '/auth/login', { ...values, keep_signed_in: values.keep_signed_in === 'on' } as any), { onDone: signIn, onError: error => setProblem(error.message) });
  if (user) return <Navigate to={next} replace />;
  return <Frame title={joining ? 'Create your account' : 'Sign in'}>
    <form className="form" onSubmit={event => { const values = fields(event); setProblem(''); enter.run(values); }}>
      {problem && <div className="problem" role="alert">{problem}</div>}
      {joining && <Field label="Your name" hint="Other learners see this name in communities."><input name="display_name" autoComplete="name" maxLength={100} required /></Field>}
      <Field label="Email address"><input name="email" type="email" autoComplete="email" required /></Field>
      <Field label="Password" hint={joining ? 'At least 10 characters. A few unrelated words work well.' : undefined}><input name="password" type="password" minLength={joining ? 10 : undefined} autoComplete={joining ? 'new-password' : 'current-password'} required /></Field>
      {joining && <Field label="Age group" hint="Teen and adult spaces are kept separate. LearnMate is not for children under 13."><select name="age_bracket" defaultValue="" required><option value="" disabled>Choose your age group</option><option value="teen">13 to 17</option><option value="adult">18 or older</option></select></Field>}
      <label className="check"><input type="checkbox" name="keep_signed_in" /><span>Keep me signed in<small>Leave this off on a shared computer.</small></span></label>
      <button className="button" disabled={enter.busy}>{enter.busy ? 'One moment…' : joining ? 'Create account' : 'Sign in'}</button>
    </form>
    <p>{joining ? <>Already have an account? <Link to={`/sign-in${keep}`}>Sign in</Link></> : <>New here? <Link to={`/sign-up${keep}`}>Create an account</Link></>}</p>
    {!joining && <p><Link to="/forgot-password">I forgot my password</Link></p>}
    <p><Link to="/">Look around first</Link></p>
  </Frame>;
}

export function ForgotPassword() {
  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState('');
  const send = useAction((values: Record<string, string>) => post('/auth/forgot-password', { email: values.email }), { onDone: () => setSent(true), onError: error => setProblem(error.message) });
  return <Frame title="Reset your password">{sent ? <p role="status">If that address has an account, a link is on its way. It works for 30 minutes.</p> : <form className="form" onSubmit={event => { const values = fields(event); setProblem(''); send.run(values); }}>{problem && <div className="problem" role="alert">{problem}</div>}<Field label="Email address" hint="We will email you a link to choose a new password."><input name="email" type="email" autoComplete="email" required /></Field><button className="button" disabled={send.busy}>Email me a link</button></form>}<p><Link to="/sign-in">Back to sign in</Link></p></Frame>;
}

/** The token arrives after # in the address, so it is never sent to a server or saved in its logs. */
export function ResetPassword() {
  const { hash } = useLocation();
  const [token] = useState(() => hash.replace(/^#(reset=)?/, ''));
  const [done, setDone] = useState(false);
  const [problem, setProblem] = useState('');
  const go = useNavigate();
  const save = useAction((password: string) => post('/auth/reset-password', { token, password }), { onDone: () => { setDone(true); go('/reset-password', { replace: true }); }, onError: error => setProblem(error.message) });
  if (done) return <Frame title="Password changed"><p role="status">You can now sign in with your new password.</p><Link className="button" to="/sign-in">Sign in</Link></Frame>;
  if (!token) return <Frame title="Reset your password"><p>This link is incomplete. Open the newest link in your email, or ask for another.</p><Link className="button" to="/forgot-password">Ask for a new link</Link></Frame>;
  return <Frame title="Choose a new password"><form className="form" onSubmit={event => { const values = fields(event); setProblem(''); save.run(values.password); }}>{problem && <div className="problem" role="alert">{problem}</div>}<Field label="New password" hint="At least 10 characters. You will be signed out everywhere else."><input name="password" type="password" minLength={10} autoComplete="new-password" required /></Field><button className="button" disabled={save.busy}>Save new password</button></form></Frame>;
}
