const API = '/api/v1';
const STORE = 'learnmate-session';
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || '';

export class ApiError extends Error {
  constructor(message, status, code) { super(message); this.status = status; this.code = code; }
}

export const readSession = () => {
  try { return JSON.parse(sessionStorage.getItem(STORE) || 'null'); }
  catch { return null; }
};
export function saveSession(value) {
  sessionStorage.setItem(STORE, JSON.stringify({ user: value.user, token: value.tokens.access_token, refresh: value.tokens.refresh_token }));
}
export function updateSessionUser(user) {
  const current = readSession();
  if (current?.token) sessionStorage.setItem(STORE, JSON.stringify({ ...current, user }));
}
export function clearSession() { sessionStorage.removeItem(STORE); }

async function send(path, options) {
  let response;
  try { response = await fetch(API + path, options); }
  catch { throw new ApiError('LearnMate could not be reached. Check your connection and try again.', 0, 'network'); }
  return { response, payload: await response.json().catch(() => ({})) };
}

// Refresh tokens work once, so every request that needs a new one waits for the same refresh.
let refreshing = null;
function refreshSession(expired) {
  if (readSession()?.token !== expired.token) return Promise.resolve();
  refreshing ||= send('/auth/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: expired.refresh }) })
    .then(({ response, payload }) => {
      if (response.ok && payload.data) return saveSession(payload.data);
      if (response.status === 401) { clearSession(); window.dispatchEvent(new Event('learnmate:signed-out')); }
      throw new ApiError(payload.error?.message || 'Your session could not be renewed. Please try again.', response.status, payload.error?.code);
    })
    .finally(() => { refreshing = null; });
  return refreshing;
}

async function request(path, options = {}, retry = true) {
  const session = readSession();
  const headers = {
    ...(options.body && !(options.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
    ...(timezone ? { 'X-Timezone': timezone } : {}),
    ...(session?.token ? { Authorization: `Bearer ${session.token}` } : {}),
    ...options.headers,
  };
  const { response, payload } = await send(path, { ...options, headers });
  if (response.status === 401 && retry && session?.refresh) {
    await refreshSession(session);
    return request(path, options, false);
  }
  if (!response.ok) throw new ApiError(payload.error?.message || 'That did not work. Please try again.', response.status, payload.error?.code);
  return payload;
}

export const api = async (path, options) => (await request(path, options)).data;

export async function apiPage(path, cursor = '', limit = 0) {
  const query = new URLSearchParams({ ...(limit ? { limit } : {}), ...(cursor ? { cursor } : {}) }).toString();
  const { data, meta } = await request(query ? `${path}${path.includes('?') ? '&' : '?'}${query}` : path);
  return { items: data, next: meta?.next_cursor || null };
}

/** Every item of a list that stays small enough to show at once. */
export async function apiAll(path) {
  let page = await apiPage(path, '', 100);
  const items = page.items;
  for (let count = 1; page.next && count < 20; count += 1) {
    page = await apiPage(path, page.next, 100);
    items.push(...page.items);
  }
  return items;
}

/** Calls onEvent(name, data) for each server-sent event until the server ends the stream. */
async function readEvents(response, onEvent) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let text = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    text += value;
    const blocks = text.split('\n\n');
    text = blocks.pop();
    for (const block of blocks) {
      const name = /^event: (.+)$/m.exec(block)?.[1];
      if (name) onEvent(name, /^data: (.*)$/m.exec(block)?.[1]);
    }
  }
}

/** Reads server-sent events until the server ends the stream. The token goes in a header, never in the address. */
export async function openStream(path, signal, onEvent, retry = true) {
  const session = readSession();
  const response = await fetch(API + path, { signal, headers: session?.token ? { Authorization: `Bearer ${session.token}` } : {} });
  if (response.status === 401 && retry && session?.refresh) {
    await refreshSession(session);
    return openStream(path, signal, onEvent, false);
  }
  if (!response.ok || !response.body) throw new ApiError('Live updates are unavailable.', response.status, 'stream');
  return readEvents(response, onEvent);
}

/** Asks the study assistant. onProgress('text', piece) and onProgress('checking') report how far the answer is. */
export async function askTutor(question, onProgress, retry = true) {
  const session = readSession();
  const response = await fetch(`${API}/ai/tutor/messages/stream`, {
    method: 'POST', body: JSON.stringify(question),
    headers: { 'Content-Type': 'application/json', ...(session?.token ? { Authorization: `Bearer ${session.token}` } : {}) },
  });
  if (response.status === 401 && retry && session?.refresh) {
    await refreshSession(session);
    return askTutor(question, onProgress, false);
  }
  if (!response.ok) {
    const problem = (await response.json().catch(() => null))?.error;
    throw new ApiError(problem?.message || 'The study assistant could not answer. Please try again.', response.status, problem?.code);
  }
  let result = null;
  await readEvents(response, (name, data) => {
    const value = JSON.parse(data || '{}');
    if (name === 'done') result = value;
    else if (name === 'error') throw new ApiError(value.message, 503, value.code);
    else onProgress(name, value.text);
  });
  if (!result) throw new ApiError('The connection was lost before the answer was ready. Please ask again.', 0, 'interrupted');
  return result;
}

export const post = (path, body = {}) => api(path, { method: 'POST', body: JSON.stringify(body) });

export function sendFile(path, file, fields) {
  const body = new FormData();
  Object.entries(fields).forEach(([name, value]) => body.append(name, value));
  body.append('file', file);
  return api(path, { method: 'POST', body });
}
