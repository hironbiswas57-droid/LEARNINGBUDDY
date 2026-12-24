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
export type Session = { user: User; token: string; refresh: string };

const API = '/api/v1';
const STORE = 'learnmate-session';
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || '';

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code = '') { super(message); }
}

export function readSession(): Session | null {
  try { return JSON.parse(sessionStorage.getItem(STORE) || 'null'); }
  catch { return null; }
}
export function saveSession(value) {
  sessionStorage.setItem(STORE, JSON.stringify({ user: value.user, token: value.tokens.access_token, refresh: value.tokens.refresh_token }));
}
export function updateSessionUser(user: User) {
  const current = readSession();
  if (current?.token) sessionStorage.setItem(STORE, JSON.stringify({ ...current, user }));
}
export function clearSession() { sessionStorage.removeItem(STORE); }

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

// Refresh tokens work once, so every request that needs a new one waits for the same refresh.
let refreshing: Promise<void> | null = null;
function refreshSession(expired: Session): Promise<void> {
  if (readSession()?.token !== expired.token) return Promise.resolve();
  refreshing ||= send('/auth/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: expired.refresh }) })
    .then(async response => {
      if (response.ok) return saveSession((await response.json()).data);
      if (response.status === 401) { clearSession(); window.dispatchEvent(new Event('learnmate:signed-out')); }
      throw await problem(response, 'Your session could not be renewed. Please try again.');
    })
    .finally(() => { refreshing = null; });
  return refreshing;
}

/** Sends a request as the signed-in person, renewing an expired session once. */
async function authorized(path: string, options: RequestInit = {}, retry = true): Promise<Response> {
  const session = readSession();
  const response = await send(path, {
    ...options,
    headers: {
      ...(typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...(timezone ? { 'X-Timezone': timezone } : {}),
      ...(session?.token ? { Authorization: `Bearer ${session.token}` } : {}),
    },
  });
  if (response.status !== 401 || !retry || !session?.refresh) return response;
  await refreshSession(session);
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
