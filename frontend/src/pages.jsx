import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiPage } from './api.js';

/**
 * Loads a long list one page at a time.
 * Chats set `older`: new messages arrive at the end, and "more" adds earlier ones at the start.
 * reload({ fresh: true }) also drops earlier messages, for when some of them may no longer be visible.
 */
export function usePages(path, { older = false, poll = 0, onError } = {}) {
  const [state, setState] = useState({ path: null, items: [], next: null });
  const latest = useRef({});
  latest.current = { path, state, onError };
  const current = state.path === path;

  const reload = useCallback(async ({ fresh = false } = {}) => {
    if (!path) return;
    try {
      const { items: loaded, path: loadedPath } = latest.current.state;
      const wanted = !older && loadedPath === path ? loaded.length : 0;
      let page = await apiPage(path);
      while (page.next && page.items.length < wanted) {
        const following = await apiPage(path, page.next);
        page = { items: [...page.items, ...following.items], next: following.next };
      }
      setState(previous => {
        if (latest.current.path !== path) return previous;
        const start = older && !fresh && previous.path === path && page.items.length ? previous.items.findIndex(item => item.id === page.items[0].id) : -1;
        return start > 0 ? { path, items: [...previous.items.slice(0, start), ...page.items], next: previous.next } : { path, ...page };
      });
    } catch (error) {
      if (latest.current.path !== path) return;
      setState(previous => previous.path === path ? previous : { path, items: [], next: null });
      latest.current.onError?.(error);
    }
  }, [path, older]);

  useEffect(() => {
    reload();
    if (!poll || !path) return undefined;
    const timer = setInterval(() => reload(), poll);
    return () => clearInterval(timer);
  }, [reload, poll, path]);

  const more = useCallback(async () => {
    const from = latest.current.state;
    if (from.path !== path || !from.next) return;
    try {
      const page = await apiPage(path, from.next);
      setState(previous => {
        if (previous.path !== path || previous.next !== from.next) return previous;
        const known = new Set(previous.items.map(item => item.feed_key || item.id));
        const added = page.items.filter(item => !known.has(item.feed_key || item.id));
        return { path, items: older ? [...added, ...previous.items] : [...previous.items, ...added], next: page.next };
      });
    } catch (error) { latest.current.onError?.(error); }
  }, [path, older]);

  const change = useCallback(update => setState(previous => ({ ...previous, items: update(previous.items) })), []);
  return { items: current ? state.items : [], loading: !!path && !current, more: current && state.next ? more : null, reload, change };
}

export function More({ list, children = 'Show more' }) {
  const [busy, setBusy] = useState(false);
  if (!list.more) return null;
  return <button type="button" className="secondary-button load-more" disabled={busy} onClick={async () => { setBusy(true); await list.more(); setBusy(false); }}>{busy ? 'Loading…' : children}</button>;
}
