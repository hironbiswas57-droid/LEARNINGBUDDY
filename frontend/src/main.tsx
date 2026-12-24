import { StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClientProvider } from '@tanstack/react-query';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { createQueryClient } from './api/queries';
import { routes } from './app/routes';
import { SessionProvider } from './app/session';
import { Notes } from './components/Notes';
import { watchForProblems } from './lib/problems';
import './styles/base.css';
import './styles/shell.css';
import './styles/features.css';

// After a release, a page that is still open may ask for a file that no longer exists. Loading again gets the new version.
window.addEventListener('vite:preloadError', event => {
  const last = Number(sessionStorage.getItem('learnmate-reloaded') || 0);
  if (Date.now() - last < 10_000) return;
  sessionStorage.setItem('learnmate-reloaded', String(Date.now()));
  event.preventDefault();
  window.location.reload();
});

watchForProblems();
const router = createBrowserRouter(routes, { basename: '/workspace' });
createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={createQueryClient()}><SessionProvider><Suspense fallback={<p className="boot">Opening LearnMate…</p>}><RouterProvider router={router} /></Suspense><Notes /></SessionProvider></QueryClientProvider></StrictMode>);

if (import.meta.env.PROD && 'serviceWorker' in navigator) window.addEventListener('load', () => { navigator.serviceWorker.register('/learnmate-sw.js').catch(() => {}); });
