import { useCallback, useEffect, useRef, type ComponentProps, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router';
import { words } from '../lib/format';

/** Names the browser tab after the screen. */
export function useTitle(title: string) {
  useEffect(() => { document.title = title === 'LearnMate' ? title : `${title} | LearnMate`; }, [title]);
}

/** Brings something new into view and moves the reading position there. */
export function reveal(element: HTMLElement | null | undefined) {
  if (!element) return;
  if (!element.matches('a, button, input, select, textarea, summary, [tabindex]')) element.tabIndex = -1;
  element.scrollIntoView({ block: 'nearest' });
  if (element.getBoundingClientRect().top < 0 || element.getBoundingClientRect().height > window.innerHeight / 2) element.scrollIntoView({ block: 'start' });
  element.focus({ preventScroll: true });
}
/** For a part of the screen that appears after someone acts. Call the function, and it is revealed once it has been drawn. */
export function useReveal<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const show = useCallback(() => { requestAnimationFrame(() => requestAnimationFrame(() => reveal(ref.current))); }, []);
  return [ref, show] as const;
}

/** The top of a screen: a coloured exercise-book cover with the title on its name plate. */
export function Cover({ title, children, action, tab }: { title: string; children?: ReactNode; action?: ReactNode; tab?: string }) {
  useTitle(tab || title);
  return <header className="cover"><div className="plate"><h1>{title}</h1>{children && <p>{children}</p>}</div>{action}</header>;
}

export function Panel({ title, note, action, children, className = '', ...rest }: { title?: string; note?: ReactNode; action?: ReactNode; children?: ReactNode; className?: string } & Omit<ComponentProps<'section'>, 'title'>) {
  return <section className={`panel ${className}`} {...rest}>
    {(title || action) && <div className="panel-head"><div>{title && <h2>{title}</h2>}{note && <p>{note}</p>}</div>{action}</div>}
    {children}
  </section>;
}

export const Loading = () => <div className="loading" role="status"><span /><span /><span /><p className="hidden-text">Loading…</p></div>;

export function Problem({ error, retry }: { error: Error; retry?: () => void }) {
  return <div className="problem" role="alert"><p>{error.message}</p>{retry && <button type="button" className="link" onClick={retry}>Try again</button>}</div>;
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="empty"><h3>{title}</h3>{children && <p>{children}</p>}{action}</div>;
}

type Loadable = { isPending: boolean; error: unknown; refetch: () => unknown; data?: any; items?: any[] };
/** Shows the right thing while a request is loading, when it failed, and when it found nothing. */
export function Loaded<T>({ from, empty, children }: { from: Loadable; empty?: ReactNode; children: (value: T) => ReactNode }) {
  if (from.isPending) return <Loading />;
  if (from.error && !from.data) return <Problem error={from.error as Error} retry={() => from.refetch()} />;
  const value = (from.items || from.data) as T;
  if (empty && Array.isArray(value) && !value.length) return <>{empty}</>;
  return <>{children(value)}</>;
}

export function More({ list, children = 'Show more' }: { list: { more: (() => unknown) | null; isFetchingNextPage: boolean }; children?: ReactNode }) {
  if (!list.more) return null;
  return <button type="button" className="button quiet more" disabled={list.isFetchingNextPage} onClick={() => list.more!()}>{list.isFetchingNextPage ? 'Loading…' : children}</button>;
}

export function Field({ label, hint, children }: { label: ReactNode; hint?: ReactNode; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}

/** Passed when moving between tabs that have their own addresses, so the page stays where it is. */
export const STAY = { state: { stay: true } };

export function Tabs<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: readonly (readonly [T, ReactNode])[]; onChange: (value: T) => void }) {
  return <div className="tabs" role="group" aria-label={label}>{options.map(([key, text]) => <button type="button" key={key} aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>)}</div>;
}

export function Choices({ legend, name, options, value, onChange }: { legend: ReactNode; name: string; options: { id: string; label: string }[]; value: string; onChange: (id: string) => void }) {
  return <fieldset className="choices"><legend>{legend}</legend>{options.map(option => <label className="choice" key={option.id}><input type="radio" name={name} checked={value === option.id} onChange={() => onChange(option.id)} required /><span>{option.label}</span></label>)}</fieldset>;
}

export function Progress({ value, label }: { value: number; label: string }) {
  const percent = Math.round(Math.min(1, Math.max(0, value || 0)) * 100);
  return <div className="progress" role="progressbar" aria-label={label} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><span style={{ width: `${percent}%` }} /></div>;
}

const CHECKS: Record<string, [string, string]> = {
  approved: ['good', 'Checked by a second AI'], ai_reviewed: ['good', 'Checked by a second AI'], verified: ['good', 'Checked'],
  expert_verified: ['good', 'Checked by an expert'], community_verified: ['good', 'Checked by the community'],
  unverified: ['warn', 'Not checked yet'], unavailable: ['warn', 'Not checked yet'], rejected: ['bad', 'Did not pass its check'],
};
export function Checked({ status }: { status?: string | null }) {
  const [tone, text] = CHECKS[status || 'unverified'] || ['', words(status!)];
  return <span className={`tag ${tone}`}>{text}</span>;
}

/** Shown to visitors where an account is needed. They come back to the same screen afterwards. */
export function SignInFirst({ title, children }: { title: string; children: ReactNode }) {
  const next = useLocation();
  const query = `?next=${encodeURIComponent(next.pathname + next.search)}`;
  return <Panel><Empty title={title} action={<div className="row"><Link className="button" to={`/sign-up${query}`}>Create a free account</Link><Link className="button quiet" to={`/sign-in${query}`}>Sign in</Link></div>}>{children}</Empty></Panel>;
}

export const External = ({ href, children, ...rest }: ComponentProps<'a'>) => <a href={/^https?:\/\//.test(href || '') ? href : undefined} target="_blank" rel="noopener noreferrer" {...rest}>{children}<span className="hidden-text"> (opens in a new tab)</span></a>;
