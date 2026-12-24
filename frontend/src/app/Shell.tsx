import { Suspense, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router';
import { useLive } from '../api/live';
import { useData, useRefresh } from '../api/queries';
import { AccountNotices } from '../components/safety';
import { Dialog } from '../components/Dialog';
import { Icon } from '../components/Icon';
import { Loading } from '../components/ui';
import { VoiceGuide } from '../components/VoiceGuide';
import { initials, minutesAndSeconds } from '../lib/format';
import { areaOf, NAV, STAFF_NAV } from './nav';
import { isStaff, useSession } from './session';
import { TimerProvider, useTimer } from './timer';

function Side({ onGo }: { onGo?: () => void }) {
  const { user } = useSession();
  const staff = STAFF_NAV.filter(entry => isStaff(user) && (!entry.admin || user?.role === 'ADMIN'));
  const groups = [...NAV, ...(staff.length ? [{ area: 'you' as const, title: 'Staff', entries: staff }] : [])];
  return <nav className="side" aria-label="Main">{groups.map(group => <div key={group.title} className={`side-group area-${group.area}`}>
    <h2>{group.title}</h2>
    <ul>{group.entries.map(entry => <li key={entry.to}><NavLink to={entry.to} end={entry.to === '/'} onClick={onGo}><Icon name={entry.icon} /><span>{entry.label}</span></NavLink></li>)}</ul>
  </div>)}<VoiceGuide /></nav>;
}

function Bell() {
  const { data } = useData<{ unread: number }>('/notifications?limit=1');
  const refresh = useRefresh();
  const [looking, setLooking] = useState(() => document.visibilityState === 'visible');
  useEffect(() => {
    const change = () => setLooking(document.visibilityState === 'visible');
    document.addEventListener('visibilitychange', change);
    return () => document.removeEventListener('visibilitychange', change);
  }, []);
  // Hidden tabs do not hold a connection. Coming back catches up.
  useLive(looking && 'notifications', () => refresh('/notifications', '/notices'), { fast: 60_000, slow: 120_000 });
  const unread = data?.unread || 0;
  return <Link className="icon-button" to="/notifications" aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}><Icon name="bell" />{unread > 0 && <span className="unread" aria-hidden="true">{unread > 99 ? '99+' : unread}</span>}</Link>;
}

/** Shows the round that is running on every screen but its own. */
function RunningTimer() {
  const { timer, seconds } = useTimer();
  const { pathname } = useLocation();
  if (!timer || pathname === '/focus') return null;
  const state = timer.over ? 'Round over' : timer.pausedAt ? 'Paused' : 'Focus';
  return <Link className="bar-link bar-timer" to="/focus" aria-label={`Focus timer, ${timer.over ? 'finished but not saved' : `${Math.ceil(seconds / 60)} minutes left${timer.pausedAt ? ', paused' : ''}`}`}><Icon name="timer" /><span className="wide-only">{state}</span>{!timer.over && <span className="bar-time">{minutesAndSeconds(seconds)}</span>}</Link>;
}

export function Shell() { return <TimerProvider><Frame /></TimerProvider>; }

function Frame() {
  const { user, signOut } = useSession();
  const [menu, setMenu] = useState(false);
  const location = useLocation();
  const go = useNavigate();
  const main = useRef<HTMLElement>(null);
  const shown = useRef(location.pathname);
  // Moving to another screen starts at its top, for people reading and for people listening.
  useEffect(() => {
    if (shown.current === location.pathname) return;
    shown.current = location.pathname;
    if (location.state?.stay) return; // A tab inside the same screen. The person is still at the tabs.
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [location.pathname, location.state]);
  const leave = async () => { setMenu(false); await signOut(); go('/'); };
  const next = `?next=${encodeURIComponent(location.pathname + location.search)}`;
  return <div className="shell">
    <a className="skip" href="#main" onClick={event => { event.preventDefault(); main.current?.focus(); }}>Skip to content</a>
    <header className="bar">
      <button type="button" className="icon-button menu" aria-label="Open menu" aria-haspopup="dialog" onClick={() => setMenu(true)}><Icon name="menu" /></button>
      <Link className="brand" to="/"><span className="brand-mark" aria-hidden="true" /><span>LearnMate</span></Link>
      <div className="bar-end"><RunningTimer />{user
        ? <><Bell /><Link className="icon-button" to="/account"><span className="avatar" aria-hidden="true">{initials(user.display_name)}</span><span className="hidden-text">Your account</span></Link><button type="button" className="link bar-link wide-only" onClick={leave}>Sign out</button></>
        : <><Link className="bar-link" to={`/sign-in${next}`}>Sign in</Link><Link className="button wide-only" to={`/sign-up${next}`}>Create account</Link></>}</div>
    </header>
    <Side />
    <main id="main" ref={main} tabIndex={-1} className={`content stack area-${areaOf(location.pathname)}`}>
      {user && <AccountNotices />}
      <Suspense fallback={<Loading />}><Outlet /></Suspense>
    </main>
    <nav className="dock" aria-label="Shortcuts">
      <NavLink to="/" end><Icon name="today" />Today</NavLink><NavLink to="/tutor"><Icon name="chat" />Ask</NavLink><NavLink to="/focus"><Icon name="timer" />Focus</NavLink><NavLink to="/communities"><Icon name="people" />People</NavLink>
      <button type="button" aria-haspopup="dialog" onClick={() => setMenu(true)}><Icon name="menu" />More</button>
    </nav>
    {menu && <Dialog title="Menu" className="drawer" bare onClose={() => setMenu(false)}><div className="row spread" style={{ padding: '.5rem .75rem 0' }}><strong>Menu</strong><button type="button" className="icon-button" aria-label="Close menu" onClick={() => setMenu(false)}><Icon name="close" /></button></div><Side onGo={() => setMenu(false)} />{user && <div style={{ padding: '0 .75rem 1.5rem' }}><button type="button" className="button quiet" onClick={leave}>Sign out</button></div>}</Dialog>}
  </div>;
}
