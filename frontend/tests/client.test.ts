import { beforeEach, expect, it, vi } from 'vitest';
import { askTutor, clearSession, get, isSignedIn, saveSession } from '../src/api/client';

const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const stream = (...chunks: string[]) => new Response(new ReadableStream({ start(controller) { chunks.forEach(chunk => controller.enqueue(new TextEncoder().encode(chunk))); controller.close(); } }));
let calls: string[];
function server(answer: (path: string, token: string) => Response) {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (path: string, options: RequestInit) => { calls.push(path); await Promise.resolve(); return answer(path, (options.headers as Record<string, string>).Authorization || ''); }));
}
const session = (token: string): any => ({ user: { id: '1' }, tokens: { access_token: token } });
beforeEach(() => saveSession(session('old')));
const renewed = () => reply(200, { data: session('new') });

it('renews an expired session once for requests made together', async () => {
  server((path, token) => path.endsWith('/refresh') ? renewed() : token === 'Bearer new' ? reply(200, { data: 'ok' }) : reply(401, {}));
  expect(await Promise.all([get('/courses'), get('/goals'), get('/quizzes' as any)])).toEqual(['ok', 'ok', 'ok']);
  expect(calls.filter(path => path.endsWith('/refresh'))).toHaveLength(1);
  expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('new');
});

it('asks for no session when nobody is signed in', async () => {
  clearSession();
  server(() => reply(200, { data: [] }));
  await get('/courses');
  expect(calls).toEqual(['/api/v1/courses']);
});

it('signs out only when the server says the session is over', async () => {
  const ended = vi.fn(); window.addEventListener('learnmate:signed-out', ended);
  server(path => path.endsWith('/refresh') ? reply(503, {}) : reply(401, {}));
  await expect(get('/courses')).rejects.toThrow();
  expect(isSignedIn()).toBe(true);
  server(() => reply(401, { error: { message: 'Over.' } }));
  await expect(get('/courses')).rejects.toThrow('Over.');
  expect(ended).toHaveBeenCalledOnce();
  // What is open stays open until the person signs in again, so nothing more is sent in the meantime.
  const asked = vi.fn(() => reply(200, { data: [] }));
  server(asked);
  await expect(get('/courses')).rejects.toMatchObject({ code: 'signed_out' });
  expect(asked).not.toHaveBeenCalled();
});

it('reads a streamed answer, even when messages arrive in pieces', async () => {
  const pieces: string[] = [];
  server(() => stream('event: text\ndata: {"te', 'xt":"Ice "}\n\nevent: text\ndata: {"text":"floats"}\n\n', 'event: checking\ndata: {}\n\nevent: done\ndata: {"answer":"Ice floats"}\n\n'));
  expect(await askTutor({ message: 'x' } as any, (name, piece) => pieces.push(name + piece))).toEqual({ answer: 'Ice floats' });
  expect(pieces).toEqual(['textIce ', 'textfloats', 'checking']);
  server(() => stream('event: text\ndata: {"text":"Ice "}\n\n'));
  await expect(askTutor({ message: 'x' } as any, () => {})).rejects.toThrow(/connection was lost/);
});
