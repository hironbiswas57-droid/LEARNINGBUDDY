import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { clearSession, get, isSignedIn, onOtherTab, post, readUser, saveSession, updateUser, type User } from '../api/client';
import { notify } from '../lib/notify';

type Value = { user: User | null; signIn: (result: Parameters<typeof saveSession>[0]) => void; signOut: () => Promise<void>; forget: () => void; update: (user: User) => void };
const Context = createContext<Value | null>(null);
export const useSession = () => useContext(Context)!;
/** For screens that only signed-in people can open. */
export const useUser = () => useSession().user!;
export const isStaff = (user: User | null) => !!user && ['MODERATOR', 'ADMIN'].includes(user.role);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState(readUser);
  // A new tab knows that someone is signed in, but not who, until the server answers.
  const [starting, setStarting] = useState(() => isSignedIn() && !readUser());
  const client = useQueryClient();

  // One person's data must never appear in the next person's screens.
  const change = useCallback((next: User | null) => { client.clear(); setUser(next); }, [client]);
  const update = useCallback((next: User) => { updateUser(next); setUser(next); }, []);

  const known = useRef(!!user);
  useEffect(() => { known.current = !!user; }, [user]);
  useEffect(() => {
    // The API client raises this only when the server confirms that the session is over.
    const ended = () => { if (known.current) notify('Your session ended. Sign in again to carry on.', 'problem'); change(null); };
    window.addEventListener('learnmate:signed-out', ended);
    const stopListening = onOtherTab(same => { if (!same) window.location.reload(); });
    if (isSignedIn()) get<User>('/auth/me').then(update).catch(() => {}).finally(() => setStarting(false));
    return () => { window.removeEventListener('learnmate:signed-out', ended); stopListening(); };
  }, [change, update]);

  const value = useMemo<Value>(() => {
    const forget = () => { clearSession(); change(null); };
    return {
      user, update, forget,
      signIn: result => { saveSession(result); change(result.user); },
      signOut: async () => { await post('/auth/logout').catch(() => {}); forget(); },
    };
  }, [user, update, change]);
  return <Context value={value}>{starting ? <p className="boot">Opening LearnMate…</p> : children}</Context>;
}
