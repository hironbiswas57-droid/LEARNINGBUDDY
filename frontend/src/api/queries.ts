import { useCallback, useEffect, useMemo, useState } from 'react';
import { keepPreviousData, QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { notify } from '../lib/notify';
import { ApiError, get, getAll, getPage, type GetPath } from './client';
import { useLive } from './live';

export const createQueryClient = () => new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: (count, error) => count < 2 && error instanceof ApiError && (error.status === 0 || error.status >= 502) },
    // Say so at once when offline, rather than waiting silently for a connection.
    mutations: { networkMode: 'always' },
  },
});

type Path = GetPath | null | undefined | false | '';

/** One resource. Pass null to wait until its address is known. */
export const useData = <T = any>(path: Path) => useQuery<T>({ queryKey: [path], queryFn: ({ signal }) => get<T>(path as GetPath, signal), enabled: !!path });

/** Search results. The last ones stay on screen until the next ones arrive. */
export const useSearch = <T = any>(path: Path) => useQuery<T>({ queryKey: [path], queryFn: ({ signal }) => get<T>(path as GetPath, signal), enabled: !!path, placeholderData: keepPreviousData });

/** A whole list that stays small enough to show at once. */
export const useAll = <T = any>(path: Path) => useQuery<T[]>({ queryKey: [path, 'all'], queryFn: ({ signal }) => getAll<T>(path as GetPath, signal), enabled: !!path });

/**
 * A long list, one page at a time. Chats set `older`: new messages arrive at the end, and `more` adds earlier ones at the start.
 * `live` names the topic that reloads the list when it changes.
 */
export function usePages<T = any>(path: Path, { older = false, live = '' as string | null | false | undefined } = {}) {
  const query = useInfiniteQuery({
    queryKey: [path, 'pages'], enabled: !!path, initialPageParam: '',
    queryFn: ({ pageParam, signal }) => getPage<T>(path as GetPath, pageParam, 0, signal),
    getNextPageParam: page => page.next,
  });
  const { refetch } = query;
  useLive(path ? live : '', refetch);
  const items = useMemo(() => {
    const pages = query.data?.pages.map(page => page.items) || [];
    const seen = new Set();
    return (older ? pages.reverse() : pages).flat().filter((item: any) => {
      const key = item.feed_key || item.id;
      if (key !== undefined && seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [query.data, older]);
  return { ...query, items, more: query.hasNextPage ? () => query.fetchNextPage() : null };
}

/** Marks everything whose address starts with one of these as out of date, so open screens load it again. */
export function useRefresh() {
  const client = useQueryClient();
  return useCallback((...prefixes: string[]) => client.invalidateQueries({ predicate: query => prefixes.some(prefix => String(query.queryKey[0]).startsWith(prefix)) }), [client]);
}

/**
 * Something a person does. Reports the outcome, prevents double submission, and reloads what changed.
 * A form that is emptied when it is sent uses `undo` to put the text back if sending fails.
 */
export function useAction<A extends any[], T>(work: (...args: A) => Promise<T>, { done, refresh = [], onDone, onError, undo }: { done?: string | ((result: T) => string); refresh?: string[]; onDone?: (result: T, ...args: A) => void; onError?: (error: Error) => void; undo?: (...args: A) => void } = {}) {
  const reload = useRefresh();
  const action = useMutation<T, Error, A>({
    mutationFn: args => work(...args),
    onSuccess: async (result, args) => {
      onDone?.(result, ...args);
      if (done) notify(typeof done === 'function' ? done(result) : done);
      if (refresh.length) await reload(...refresh);
    },
    onError: (error, args) => { undo?.(...args); if (onError) onError(error); else notify(error.message, 'problem'); },
  });
  return { run: (...args: A) => { if (!action.isPending) action.mutate(args); }, busy: action.isPending };
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => { const timer = setTimeout(() => setSettled(value), ms); return () => clearTimeout(timer); }, [value, ms]);
  return settled;
}
