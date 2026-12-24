import { beforeEach, expect, it, vi } from 'vitest';
import { askTutor, get, readSession } from '../src/api/client';

const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const stream = (...chunks: string[]) => new Response(new ReadableStream({ start(controller) { chunks.forEach(chunk => controller.enqueue(new TextEncoder().encode(chunk))); controller.close(); } }));
let calls: string[];
function server(answer: (path: string, token: string) => Response) {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (path: string, options: RequestInit) => { calls.push(path); await Promise.resolve(); return answer(path, (options.headers as Record<string, string>).Authorization || ''); }));
}
beforeEach(() => sessionStorage.setItem('learnmate-session', JSON.stringify({ user: { id: '1' }, token: 'old', refresh: 'r1' })));
const renewed = reply.bind(null, 200, { data: { user: { id: '1' }, tokens: { access_token: 'new', refresh_token: 'r2' } } });

it('renews an expired session once for requests made together', async () => {
  server((path, token) => path.endsWith('/refresh') ? renewed() : token === 'Bearer new' ? reply(200, { data: 'ok' }) : reply(401, {}));
  expect(await Promise.all([get('/courses'), get('/goals'), get('/quizzes' as any)])).toEqual(['ok', 'ok', 'ok']);
  expect(calls.filter(path => path.endsWith('/refresh'))).toHaveLength(1);
  expect(readSession()?.refresh).toBe('r2');
});

it('signs out only when the server says the session is over', async () => {
  const ended = vi.fn(); window.addEventListener('learnmate:signed-out', ended);
  server(path => path.endsWith('/refresh') ? reply(503, {}) : reply(401, {}));
  await expect(get('/courses')).rejects.toThrow();
  expect(readSession()).not.toBeNull();
  server(() => reply(401, { error: { message: 'Over.' } }));
  await expect(get('/courses')).rejects.toThrow('Over.');
  expect(readSession()).toBeNull();
  expect(ended).toHaveBeenCalledOnce();
});

it('reads a streamed answer, even when messages arrive in pieces', async () => {
  const pieces: string[] = [];
  server(() => stream('event: text\ndata: {"te', 'xt":"Ice "}\n\nevent: text\ndata: {"text":"floats"}\n\n', 'event: checking\ndata: {}\n\nevent: done\ndata: {"answer":"Ice floats"}\n\n'));
  expect(await askTutor({ message: 'x' } as any, (name, piece) => pieces.push(name + piece))).toEqual({ answer: 'Ice floats' });
  expect(pieces).toEqual(['textIce ', 'textfloats', 'checking']);
  server(() => stream('event: text\ndata: {"text":"Ice "}\n\n'));
  await expect(askTutor({ message: 'x' } as any, () => {})).rejects.toThrow(/connection was lost/);
});
