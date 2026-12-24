import { lazy, useEffect, type ComponentType } from 'react';
import { Link, Navigate, useLocation, useRouteError, type RouteObject } from 'react-router';
import { Cover, Empty, Panel, useTitle } from '../components/ui';
import { reportProblem } from '../lib/problems';
import { Shell } from './Shell';

/** Each screen's code is downloaded when it is first opened. */
const screen = (load: () => Promise<any>, name = 'default') => { const Screen = lazy(async () => ({ default: (await load())[name] as ComponentType })); return <Screen />; };
const auth = () => import('../features/Auth');
const courses = () => import('../features/Courses');
const labs = () => import('../features/Labs');
const quizzes = () => import('../features/Quizzes');
const career = () => import('../features/Career');
const communities = () => import('../features/Communities');
const staff = () => import('../features/Staff');

const SECTIONS: Record<string, string> = { curiosity: '/curiosity', sessions: '/rooms', learn: '/courses', pdfs: '/notes', tools: '/study-views', assessments: '/quizzes', community: '/communities' };
/** Links shared before screens had their own addresses keep working. */
export function oldAddress(search: string, hash: string): string | null {
  const query = new URLSearchParams(search);
  if (hash.startsWith('#reset=')) return `/reset-password${hash}`;
  if (query.get('session')) return `/rooms/${encodeURIComponent(query.get('session')!)}`;
  if (query.get('mode')) return query.get('mode') === 'register' ? '/sign-up' : '/sign-in';
  const section = query.get('section');
  return section ? SECTIONS[section] || `/${encodeURIComponent(section)}` : null;
}
const today = screen(() => import('../features/Today'));
function Start() {
  const { search, hash } = useLocation();
  const moved = oldAddress(search, hash);
  return moved ? <Navigate to={moved} replace /> : today;
}

const Missing = () => <><Cover title="Page not found" /><Panel><Empty title="There is nothing at this address" action={<Link className="button" to="/">Go to Today</Link>}>The link may be old or mistyped.</Empty></Panel></>;
export function Broken() {
  const error = useRouteError();
  // Each screen's code is loaded when it is first opened, which fails without a connection.
  const offline = !navigator.onLine || /dynamically imported module|importing a module script|failed to fetch/i.test(String((error as Error)?.message));
  useTitle(offline ? 'No connection' : 'Something went wrong');
  useEffect(() => { console.error('LearnMate could not show this screen', error); if (!offline) reportProblem(error); }, [error, offline]);
  return <main className="auth"><div className="panel stack" role="alert"><h1>{offline ? 'This screen could not be loaded' : 'Something went wrong here'}</h1><p>{offline ? 'Check your connection, then load it again. Screens you have opened before still work without one.' : 'Your saved work is safe. Load the page again to carry on.'}</p><div className="row"><button type="button" className="button" onClick={() => window.location.reload()}>Load again</button><a href="/workspace">Go to Today</a></div></div></main>;
}

export const routes: RouteObject[] = [{ errorElement: <Broken />, children: [
  { path: '/sign-in', element: screen(auth, 'SignIn') }, { path: '/sign-up', element: screen(auth, 'SignUp') },
  { path: '/forgot-password', element: screen(auth, 'ForgotPassword') }, { path: '/reset-password', element: screen(auth, 'ResetPassword') },
  { element: <Shell />, children: [{ errorElement: <Broken />, children: [
    { path: '/', element: <Start /> },
    { path: '/courses', element: screen(courses) }, { path: '/courses/:id', element: screen(courses, 'CoursePage') }, { path: '/courses/:id/certificate', element: screen(courses, 'Certificate') },
    { path: '/tutor/:id?', element: screen(() => import('../features/Tutor')) },
    { path: '/answers', element: screen(() => import('../features/Answers')) },
    { path: '/curiosity/:tab?', element: screen(() => import('../features/Curiosity')) },
    { path: '/focus', element: screen(() => import('../features/Focus')) },
    { path: '/quizzes', element: screen(quizzes) }, { path: '/quizzes/:id', element: screen(quizzes, 'QuizPage') },
    { path: '/labs/:tab?', element: screen(labs) }, { path: '/labs/experiments/:id', element: screen(labs, 'Experiment') },
    { path: '/study-views', element: screen(() => import('../features/StudyViews')) },
    { path: '/notes/:id?', element: screen(() => import('../features/Notes')) },
    { path: '/career', element: screen(career) }, { path: '/career/:id', element: screen(career, 'CareerTask') },
    { path: '/communities', element: screen(communities) }, { path: '/communities/:id/:tab?/:peer?', element: screen(communities, 'CommunityPage') },
    { path: '/rooms', element: screen(() => import('../features/Rooms')) }, { path: '/rooms/:id', element: screen(() => import('../features/Room')) },
    { path: '/goals', element: screen(() => import('../features/Goals')) },
    { path: '/account', element: screen(() => import('../features/Account')) },
    { path: '/notifications', element: screen(() => import('../features/Notifications')) },
    { path: '/feedback', element: screen(() => import('../features/Feedback')) },
    { path: '/journeys/:id?', element: screen(() => import('../features/Journeys')) },
    { path: '/staff/safety', element: screen(staff, 'SafetyDesk') }, { path: '/staff/feedback', element: screen(staff, 'FeedbackInbox') }, { path: '/staff/ai-review', element: screen(staff, 'AiReview') }, { path: '/staff/service', element: screen(staff, 'Service') },
    { path: '*', element: <Missing /> },
  ] }] },
] }];
