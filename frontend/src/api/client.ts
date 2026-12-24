import type { paths } from './schema';

/* Paths and request bodies are checked against the server's own description of its API (npm run types). */
type Method = 'get' | 'post' | 'patch' | 'put' | 'delete';
type Short<P> = P extends `/api/v1${infer Rest}` ? Rest : never;
type Fill<P extends string> = P extends `${infer Start}{${string}}${infer End}` ? `${Start}${string}${Fill<End>}` : P;
type With<M extends Method> = { [K in keyof paths]: paths[K] extends Record<M, { responses: unknown }> ? Short<K> : never }[keyof paths];
type PathFor<M extends Method> = Fill<With<M>>;
type JsonBody<K, M extends Method> = `/api/v1${K & string}` extends infer Full extends keyof paths
  ? paths[Full] extends Record<M, { requestBody?: { content: { 'application/json': infer Body } } }> ? Body : Record<string, never> : never;
type BodyFor<P, M extends Method> = { [K in With<M>]: P extends Fill<K> ? JsonBody<K, M> : never }[With<M>];
export type GetPath = PathFor<'get'> | `${PathFor<'get'>}?${string}`;

export type User = { id: string; email: string; display_name: string; age_bracket: 'teen' | 'adult' | null; age_confirmed: boolean; role: 'LEARNER' | 'MODERATOR' | 'ADMIN'; social_suspended: boolean; preferred_language: string };

const API = '/api/v1';
const PERSON = 'learnmate-person';
const SIGNED_IN = 'learnmate-signed-in';
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || '';

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code = '') { super(message); }
}

/*
 * The refresh token is in a cookie that no script can read, and the short-lived access token is only in memory.
 * What is stored here is not secret: who is signed in, so that a reload does not flash the signed-out page, and
 * a mark that all tabs share, so that they sign out together.
 */
let access = '';
// The server has confirmed that the session is over. Nothing is asked for until someone signs in again.
let over = false;
export const isSignedIn = () => !!localStorage.getItem(SIGNED_IN);
export function readUser(): User | null {
  try {
    const user = JSON.parse(sessionStorage.getItem(PERSON) || 'null');
    return user && user.id === localStorage.getItem(SIGNED_IN) ? user : null;
  } catch { return null; }
}
export function updateUser(user: User) { sessionStorage.setItem(PERSON, JSON.stringify(user)); }
export function saveSession(value: { user: User; tokens: { access_token: string } }) {
  access = value.tokens.access_token;
  over = false;
  updateUser(value.user);
  localStorage.setItem(SIGNED_IN, value.user.id);
}
export function clearSession() { access = ''; over = false; sessionStorage.removeItem(PERSON); localStorage.removeItem(SIGNED_IN); }
/** Calls back when another tab signs out, or signs in as someone else. */
export function onOtherTab(change: (same: boolean) => void) {
  const listen = (event: StorageEvent) => { if (event.key === SIGNED_IN || event.key === null) change(!!event.newValue && event.newValue === event.oldValue); };
  window.addEventListener('storage', listen);
  return () => window.removeEventListener('storage', listen);
}

async function send(path: string, options: RequestInit) {
  let response: Response;
  try { response = await fetch(API + path, options); }
  catch (error) {
    if ((error as Error).name === 'AbortError') throw error;
    throw new ApiError('LearnMate could not be reached. Check your connection and try again.', 0, 'network');
  }
  return response;
}

const problem = async (response: Response, fallback: string) => {
  const body = (await response.json().catch(() => null))?.error;
  return new ApiError(body?.message || fallback, response.status, body?.code);
};

// Refresh tokens work once. Requests that need one share it, and tabs take turns.
let refreshing: Promise<void> | null = null;
async function inTurn(work: () => Promise<void>) { if (navigator.locks) await navigator.locks.request('learnmate-refresh', work); else await work(); }
function refreshSession(expired: string): Promise<void> {
  if (access !== expired) return Promise.resolve();
  refreshing ||= inTurn(async () => {
    const response = await send('/auth/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Session-Mode': 'cookie' }, body: '{}' });
    if (response.ok) return saveSession((await response.json()).data);
    if (response.status === 401) { access = ''; over = true; window.dispatchEvent(new Event('learnmate:signed-out')); }
    throw await problem(response, 'Your session could not be renewed. Please try again.');
  }).finally(() => { refreshing = null; });
  return refreshing;
}

/** Another tab may have signed in again since this one was refused. */
export const askAgain = () => { over = false; return get<User>('/auth/me'); };

/** Sends a request as the signed-in person, renewing an expired session once. */
async function authorized(path: string, options: RequestInit = {}, retry = true): Promise<Response> {
  const entering = path.startsWith('/auth/') && path !== '/auth/me';
  if (over && !entering) throw new ApiError('Sign in again to carry on.', 401, 'signed_out');
  if (!access && isSignedIn() && !over) await refreshSession('');
  const token = access;
  const response = await send(path, {
    ...options,
    headers: {
      ...(typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...(timezone ? { 'X-Timezone': timezone } : {}),
      ...(path.startsWith('/auth/') ? { 'X-Session-Mode': 'cookie' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (response.status !== 401 || !retry || !token) return response;
  await refreshSession(token);
  return authorized(path, options, false);
}

async function request(path: string, options?: RequestInit) {
  const response = await authorized(path, options);
  if (!response.ok) throw await problem(response, 'That did not work. Please try again.');
  return response.json();
}

const sending = <M extends Method>(method: M) => async <T = any, const P extends PathFor<M> = PathFor<M>>(path: P, body?: BodyFor<P, M>): Promise<T> =>
  (await request(path, { method: method.toUpperCase(), ...(method === 'delete' && !body ? {} : { body: JSON.stringify(body || {}) }) })).data;

export const get = async <T = any>(path: GetPath, signal?: AbortSignal): Promise<T> => (await request(path, { signal })).data;
export const post = sending('post');
export const patch = sending('patch');
export const put = sending('put');
export const remove = sending('delete');

export type PageOf<T> = { items: T[]; next: string | null };
export async function getPage<T = any>(path: GetPath, cursor = '', limit = 0, signal?: AbortSignal): Promise<PageOf<T>> {
  const query = new URLSearchParams({ ...(limit ? { limit: String(limit) } : {}), ...(cursor ? { cursor } : {}) }).toString();
  const { data, meta } = await request(query ? `${path}${path.includes('?') ? '&' : '?'}${query}` : path, { signal });
  return { items: data, next: meta?.next_cursor || null };
}

/** Every item of a list that stays small enough to show at once. */
export async function getAll<T = any>(path: GetPath, signal?: AbortSignal): Promise<T[]> {
  let page = await getPage<T>(path, '', 100, signal);
  const items = page.items;
  for (let count = 1; page.next && count < 20; count += 1) {
    page = await getPage<T>(path, page.next, 100, signal);
    items.push(...page.items);
  }
  return items;
}

export function sendFile<T = any>(path: '/documents' | '/community/files', file: File, fields: Record<string, string | boolean>): Promise<T> {
  const body = new FormData();
  Object.entries(fields).forEach(([name, value]) => body.append(name, String(value)));
  body.append('file', file);
  return request(path, { method: 'POST', body }).then(result => result.data);
}

export async function getFile(path: `/documents/${string}/file`): Promise<Blob> {
  const response = await authorized(path);
  if (!response.ok) throw await problem(response, 'That file could not be opened.');
  return response.blob();
}

/** Calls onEvent(name, data) for each server-sent event until the server ends the stream. */
async function readEvents(response: Response, onEvent: (name: string, data: string) => void) {
  const reader = response.body!.pipeThrough(new TextDecoderStream() as any).getReader() as ReadableStreamDefaultReader<string>;
  let text = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    text += value;
    const blocks = text.split('\n\n');
    text = blocks.pop()!;
    for (const block of blocks) {
      const name = /^event: (.+)$/m.exec(block)?.[1];
      if (name) onEvent(name, /^data: (.*)$/m.exec(block)?.[1] || '');
    }
  }
}

/** Follows live updates. The token goes in a header, never in the address. */
export async function openStream(topic: string, signal: AbortSignal, onEvent: (name: string) => void) {
  const response = await authorized(`/events?topic=${encodeURIComponent(topic)}`, { signal });
  if (!response.ok || !response.body) throw new ApiError('Live updates are unavailable.', response.status, 'stream');
  return readEvents(response, onEvent);
}

/** Asks the study assistant. onProgress('text', piece) and onProgress('checking') report how far the answer is. */
export async function askTutor(question: BodyFor<'/ai/tutor/messages/stream', 'post'>, onProgress: (name: string, piece: string) => void, signal?: AbortSignal) {
  const response = await authorized('/ai/tutor/messages/stream', { method: 'POST', body: JSON.stringify(question), signal });
  if (!response.ok) throw await problem(response, 'The study assistant could not answer. Please try again.');
  let result: any = null;
  await readEvents(response, (name, data) => {
    const value = JSON.parse(data || '{}');
    if (name === 'done') result = value;
    else if (name === 'error') throw new ApiError(value.message, 503, value.code);
    else onProgress(name, value.text || '');
  });
  if (!result) throw new ApiError('The connection was lost before the answer was ready. Please ask again.', 0, 'interrupted');
  return result;
}
