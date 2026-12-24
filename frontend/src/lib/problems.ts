import { post } from '../api/client';

const told = new Set<string>();

/** Tells the server that a screen failed: the type of error and the screen's name. Messages can hold private text, so they are never sent. */
export function reportProblem(error: unknown) {
  const type = error instanceof Error ? error.name : 'Error';
  const screen = window.location.pathname.split('/')[2] || 'today';
  const key = `${type} ${screen}`;
  if (told.has(key) || told.size >= 5) return;
  told.add(key);
  post('/screen-errors', { error: type, screen }).catch(() => {});
}

export function watchForProblems() {
  window.addEventListener('error', event => { if (event.error) reportProblem(event.error); });
  window.addEventListener('unhandledrejection', event => reportProblem(event.reason));
}
