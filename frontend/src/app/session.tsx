import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ApiError, askAgain, clearSession, get, isSignedIn, onOtherTab, post, readUser, saveSession, updateUser, type User } from '../api/client';
import { useAction } from '../api/queries';
import { Dialog } from '../components/Dialog';
import { Field } from '../components/ui';

type Result = Parameters<typeof saveSession>[0];
type Value = { user: User | null; signIn: (result: Result) => void; signOut: () => Promise<void>; forget: () => void; update: (user: User) => void };
const Context = createContext<Value | null>(null);
export const useSession = () => useContext(Context)!;
/** For screens that only signed-in people can open. */
export const useUser = () => useSession().user!;
export const isStaff = (user: User | null) => !!user && ['MODERATOR', 'ADMIN'].includes(user.role);

const RETRY = [2000, 4000, 8000, 15_000, 30_000];

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState(readUser);
  // A new tab knows that someone is signed in, but not who, until the server answers.
  const [starting, setStarting] = useState(() => isSignedIn() && !readUser());
  const [trouble, setTrouble] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [ended, setEnded] = useState(false);
  const client = useQueryClient();

  // One person's data must never appear in the next person's screens.
  const change = useCallback((next: User | null) => { client.clear(); setUser(next); setEnded(false); }, [client]);
  const update = useCallback((next: User) => { updateUser(next); setUser(next); }, []);
  const known = useRef(user);
  useEffect(() => { known.current = user; }, [user]);

  useEffect(() => {
    // The API client raises this only when the server confirms that the session is over. Whatever is open stays open.
    const over = () => { if (known.current) setEnded(true); else { clearSession(); change(null); } };
    window.addEventListener('learnmate:signed-out', over);
    const stopListening = onOtherTab(same => { if (!same) window.location.reload(); });
    return () => { window.removeEventListener('learnmate:signed-out', over); stopListening(); };
  }, [change]);

  useEffect(() => {
    if (!isSignedIn()) return undefined;
    let later: ReturnType<typeof setTimeout>;
    let left = false;
    get<User>('/auth/me').then(next => { if (!left) { update(next); setStarting(false); } }, error => {
      if (left) return;
      if (error instanceof ApiError && error.status === 401) return setStarting(false);
      // The server or the connection failed, which says nothing about the session.
      setTrouble((error as Error).message);
      if (!known.current) later = setTimeout(() => setAttempt(count => count + 1), RETRY[Math.min(attempt, RETRY.length - 1)]);
    });
    return () => { left = true; clearTimeout(later); };
  }, [attempt, update]);

  const back = useCallback((next: User) => { if (next.id !== known.current?.id) return change(next); update(next); setEnded(false); client.invalidateQueries(); }, [change, update, client]);
  const value = useMemo<Value>(() => {
    const forget = () => { clearSession(); change(null); };
    return {
      user, update, forget,
      signIn: result => { saveSession(result); change(result.user); },
      signOut: async () => { await post('/auth/logout').catch(() => {}); forget(); },
    };
  }, [user, update, change]);
  return <Context value={value}>{!starting ? children : <main className="boot"><p>Opening LearnMate…</p>{trouble && <div className="stack tight" role="status"><p>{trouble} You are still signed in, and we keep trying.</p><div><button type="button" className="button" onClick={() => setAttempt(count => count + 1)}>Try now</button></div></div>}</main>}
    {ended && user && <SignInAgain user={user} onDone={back} onLeave={value.forget} />}</Context>;
}

/** Shown over whatever was open, so nothing that was typed is lost. */
function SignInAgain({ user, onDone, onLeave }: { user: User; onDone: (user: User) => void; onLeave: () => void }) {
  const [problem, setProblem] = useState('');
  const enter = useAction((password: string, keep: boolean) => post<Result>('/auth/login', { email: user.email, password, keep_signed_in: keep } as any), { onDone: result => { saveSession(result); onDone(result.user); }, onError: error => setProblem(error.message) });
  useEffect(() => {
    const look = () => { if (document.visibilityState === 'visible') askAgain().then(onDone, () => {}); };
    document.addEventListener('visibilitychange', look);
    return () => document.removeEventListener('visibilitychange', look);
  }, [onDone]);
  return <Dialog title="Sign in again to carry on" onClose={() => {}} keep closable={false}>
    <p>Your session ended. What you have open is still here.</p>
    <form className="form" onSubmit={event => { event.preventDefault(); const form = new FormData(event.currentTarget); setProblem(''); enter.run(String(form.get('password')), form.get('keep') === 'on'); }}>
      {problem && <div className="problem" role="alert">{problem}</div>}
      <Field label="Email address"><input type="email" value={user.email} readOnly autoComplete="username" /></Field>
      <Field label="Password"><input name="password" type="password" autoComplete="current-password" required /></Field>
      <label className="check"><input type="checkbox" name="keep" /><span>Keep me signed in<small>Leave this off on a shared computer.</small></span></label>
      <div className="row"><button className="button" disabled={enter.busy}>{enter.busy ? 'One moment…' : 'Sign in'}</button><button type="button" className="button quiet" onClick={onLeave}>Sign out instead</button></div>
    </form>
  </Dialog>;
}
