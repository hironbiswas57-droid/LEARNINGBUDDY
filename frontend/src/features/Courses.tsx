import { useEffect, useRef, type ReactNode } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { post } from '../api/client';
import { useAction, useData } from '../api/queries';
import { useSession } from '../app/session';
import { Icon } from '../components/Icon';
import { Cover, Empty, Loaded, Panel, Progress, SignInFirst, reveal, useTitle } from '../components/ui';
import { count, fullDate } from '../lib/format';
import { bookColour } from '../lib/subjects';

type Course = { id: string; title: string; description: string; subject: string; level: string; lesson_count: number; duration_minutes: number; progress: number; enrolled: number };
const CHANGED = ['/courses', '/analytics', '/learners'];

export default function Courses() {
  const { user } = useSession();
  const courses = useData<Course[]>('/courses');
  const go = useNavigate();
  const start = useAction((course: Course) => post(`/courses/${course.id}/enroll`), { refresh: CHANGED, onDone: (_, course) => go(`/courses/${course.id}`) });
  return <><Cover title="Courses">Short lessons you can do in any order. Finish them all to earn a certificate.</Cover>
    {!user && <SignInFirst title="Start a course">Look through the courses below. Create a free account to open the lessons and keep your progress.</SignInFirst>}
    <Loaded<Course[]> from={courses} empty={<Panel><Empty title="No courses for your age group yet">Try the quizzes or the answer library in the meantime.</Empty></Panel>}>{list => <ul className="books">{list.map(course => <li className="book" key={course.id} style={{ '--cover': bookColour(course.subject) } as any}>
        <div className="plate"><small>{course.subject}, {course.level.toLowerCase()}</small><h2>{course.title}</h2><p>{course.description}</p></div>
        <div className="book-foot"><span>{count(course.lesson_count, 'lesson')}, about {course.duration_minutes} min</span>{course.enrolled ? <><Progress value={course.progress} label={`Progress in ${course.title}`} /><Link className="button" to={`/courses/${course.id}`}>{course.progress >= 1 ? 'Look back' : 'Carry on'}<span className="hidden-text"> with {course.title}</span></Link></> : user ? <button type="button" className="button" disabled={start.busy} onClick={() => start.run(course)}>Start<span className="hidden-text"> {course.title}</span></button> : <Link className="button" to={`/sign-up?next=${encodeURIComponent(`/courses/${course.id}`)}`}>Sign up to start<span className="hidden-text"> {course.title}</span></Link>}</div>
      </li>)}</ul>}</Loaded>
  </>;
}

export function CoursePage() {
  const { id } = useParams();
  const { user } = useSession();
  const courses = useData<Course[]>(user && '/courses');
  const course = courses.data?.find(item => item.id === id);
  const lessons = useData<any[]>(!!course?.enrolled && `/courses/${id!}/lessons`);
  const start = useAction(() => post(`/courses/${id!}/enroll`), { refresh: CHANGED });
  const go = useNavigate();
  const list = useRef<HTMLOListElement>(null);
  const finish = useAction((lesson: any) => post(`/lessons/${lesson.id}/complete`), {
    refresh: CHANGED, done: (result: any) => result.certificate_id ? 'Course finished. Here is your certificate.' : result.xp_awarded ? `Lesson done. You earned ${result.xp_awarded} points.` : 'Lesson done.',
    onDone: (result: any) => { if (result.certificate_id) go(`/courses/${id}/certificate`); else next.current = true; },
  });
  // The finished lesson closes, so continue from the one that opens.
  const next = useRef(false);
  const steps = lessons.data;
  useEffect(() => { if (next.current && steps) { next.current = false; reveal(list.current?.querySelector<HTMLElement>('details[open] summary')); } }, [steps]);
  if (!user) return <><Cover title="Course" /><SignInFirst title="Sign in to open this course">Your lessons and progress are saved to your account.</SignInFirst></>;
  if (courses.data && !course) return <><Cover title="Course" /><Panel><Empty title="We could not find that course" action={<Link className="button" to="/courses">See all courses</Link>} /></Panel></>;
  const current = lessons.data?.find(lesson => !lesson.completed)?.id;
  return <><Cover title={course?.title || 'Course'} action={course && course.progress >= 1 && <Link className="button" to={`/courses/${id}/certificate`}>See your certificate</Link>}>{course?.description}</Cover>
    <div><Link to="/courses">All courses</Link></div>
    {course && !course.enrolled ? <Panel><Empty title="You have not started this course" action={<button type="button" className="button" disabled={start.busy} onClick={() => start.run()}>Start this course</button>}>{count(course.lesson_count, 'lesson')}, about {course.duration_minutes} min. Your progress is saved as you go.</Empty></Panel>
      : <Loaded<any[]> from={courses.data ? lessons : courses}>{items => <ol className="lessons" ref={list}>{items.map(lesson => <li key={lesson.id} className="panel"><details open={lesson.id === current} key={`${lesson.id}-${lesson.id === current}`}><summary><span className={`lesson-tick ${lesson.completed ? 'done' : ''}`}>{lesson.completed ? <Icon name="check" /> : null}<span className="hidden-text">{lesson.completed ? 'Done: ' : 'To do: '}</span></span><h2>{lesson.title}</h2></summary><div className="prose stack tight"><Lesson text={String(lesson.content)} />{!lesson.completed && <div><button type="button" className="button" disabled={finish.busy} onClick={() => finish.run(lesson)}>I have finished this lesson</button></div>}</div></details></li>)}</ol>}</Loaded>}
  </>;
}

/** Paragraphs, with `code` between backticks. Lines that are only code form one block. */
function Lesson({ text }: { text: string }) {
  const parts: ReactNode[] = [];
  let block: string[] = [];
  const close = () => { if (block.length) parts.push(<pre className="code" key={parts.length} tabIndex={0}>{block.join('\n')}</pre>); block = []; };
  for (const line of text.split(/\n+/)) {
    const only = /^`([^`]+)`$/.exec(line);
    if (only) { block.push(only[1]); continue; }
    close();
    parts.push(<p key={parts.length}>{line.split(/`([^`]+)`/).map((part, index) => index % 2 ? <code key={index}>{part}</code> : part)}</p>);
  }
  close();
  return <>{parts}</>;
}

export function Certificate() {
  const { id } = useParams();
  const certificate = useData(`/courses/${id!}/certificate`);
  useTitle('Certificate');
  return <><div className="row no-print"><Link to={`/courses/${id}`}>Back to the course</Link></div><Loaded<any> from={certificate}>{value => <article className="certificate"><h1>Certificate of completion</h1><p>This is to say that</p><strong>{value.display_name}</strong><p>finished every lesson of</p><strong>{value.course_title}</strong><p>on {fullDate(value.issued_at)}, with LearnMate.</p><small>Certificate number {value.id}</small></article>}</Loaded>{certificate.data && <div className="no-print"><button type="button" className="button" onClick={() => window.print()}>Print or save as PDF</button></div>}</>;
}
