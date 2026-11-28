const API = '/api/v1';
export const readSession = () => {
  try { return JSON.parse(sessionStorage.getItem('learnmate-session') || 'null'); }
  catch { return null; }
};

export async function api(path, options = {}, retry = true) {
  const session = readSession();
  const headers = { ...(options.body && !(options.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}), ...(session?.token ? { Authorization: `Bearer ${session.token}` } : {}), ...(options.headers || {}) };
  const response = await fetch(API + path, { ...options, headers });
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401 && retry && session?.refresh) {
    const rotated = await fetch(API + '/auth/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: session.refresh }) }).then(r => r.json()).catch(() => ({}));
    if (rotated.data) {
      sessionStorage.setItem('learnmate-session', JSON.stringify({ user: rotated.data.user, token: rotated.data.tokens.access_token, refresh: rotated.data.tokens.refresh_token }));
      return api(path, options, false);
    }
  }
  if (!response.ok) throw new Error(payload.error?.message || 'That did not work. Please try again.');
  return payload.data;
}

export function saveSession(value) {
  sessionStorage.setItem('learnmate-session', JSON.stringify({ user: value.user, token: value.tokens.access_token, refresh: value.tokens.refresh_token }));
}
