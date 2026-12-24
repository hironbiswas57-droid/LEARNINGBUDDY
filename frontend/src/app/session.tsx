import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { clearSession, get, post, readSession, saveSession, updateSessionUser, type User } from '../api/client';
import { notify } from '../lib/notify';

type Value = { user: User | null; signIn: (result: unknown) => void; signOut: () => Promise<void>; forget: () => void; update: (user: User) => void };
const Context = createContext<Value | null>(null);
export const useSession = () => useContext(Context)!;
/** For screens that only signed-in people can open. */
export const useUser = () => useSession().user!;
export const isStaff = (user: User | null) => !!user && ['MODERATOR', 'ADMIN'].includes(user.role);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState(() => readSession()?.user || null);
  const client = useQueryClient();

  // One person's data must never appear in the next person's screens.
  const change = useCallback((next: User | null) => { client.clear(); setUser(next); }, [client]);
  const update = useCallback((next: User) => { updateSessionUser(next); setUser(next); }, []);

  useEffect(() => {
    // The API client raises this only when the server confirms that the session is over.
    const ended = () => { change(null); notify('Your session ended. Sign in again to carry on.', 'problem'); };
    window.addEventListener('learnmate:signed-out', ended);
    if (readSession()) get<User>('/auth/me').then(update).catch(() => {});
    return () => window.removeEventListener('learnmate:signed-out', ended);
  }, [change, update]);

  const value = useMemo<Value>(() => {
    const forget = () => { clearSession(); change(null); };
    return {
      user, update, forget,
      signIn: result => { saveSession(result); change(readSession()!.user); },
      signOut: async () => { await post('/auth/logout').catch(() => {}); forget(); },
    };
  }, [user, update, change]);
  return <Context value={value}>{children}</Context>;
}
