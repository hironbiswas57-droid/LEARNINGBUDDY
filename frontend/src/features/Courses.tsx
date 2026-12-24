import { Link, useNavigate, useParams } from 'react-router';
import { post } from '../api/client';
import { useAction, useData } from '../api/queries';
import { useSession } from '../app/session';
import { Icon } from '../components/Icon';
import { Cover, Empty, Loaded, Panel, Progress, SignInFirst, useTitle } from '../components/ui';
import { count, fullDate } from '../lib/format';
import { bookColour } from '../lib/subjects';

type Course = { id: string; title: string; description: string; subject: string; level: string; lesson_count: number; duration_minutes: number; progress: number; enrolled: number };
const CHANGED = ['/courses', '/analytics', '/learners'];

export default function Courses() {
  const { user } = useSession();
  const courses = useData<Course[]>(user && '/courses');
  const go = useNavigate();
  const start = useAction((course: Course) => post(`/courses/${course.id}/enroll`), { refresh: CHANGED, onDone: (_, course) => go(`/courses/${course.id}`) });
  return <><Cover title="Courses">Short lessons you can do in any order. Finish them all to earn a certificate.</Cover>
    {!user ? <SignInFirst title="Start a course">Create a free account to choose a course and keep your progress.</SignInFirst>
      : <Loaded<Course[]> from={courses} empty={<Panel><Empty title="No courses for your age group yet">Try the quizzes or the answer library in the meantime.</Empty></Panel>}>{list => <ul className="books">{list.map(course => <li className="book" key={course.id} style={{ '--cover': bookColour(course.subject) } as any}>
        <div className="plate"><small>{course.subject}, {course.level.toLowerCase()}</small><h2>{course.title}</h2><p>{course.description}</p></div>
        <div className="book-foot"><span>{count(course.lesson_count, 'lesson')}, about {course.duration_minutes} min</span>{course.enrolled ? <><Progress value={course.progress} label={`Progress in ${course.title}`} /><Link className="button" to={`/courses/${course.id}`}>{course.progress >= 1 ? 'Look back' : 'Carry on'}<span className="hidden-text"> with {course.title}</span></Link></> : <button type="button" className="button" disabled={start.busy} onClick={() => start.run(course)}>Start<span className="hidden-text"> {course.title}</span></button>}</div>
      </li>)}</ul>}</Loaded>}
  </>;
}

export function CoursePage() {
  const { id } = useParams();
  const { user } = useSession();
  const courses = useData<Course[]>(user && '/courses');
  const lessons = useData<any[]>(user && `/courses/${id!}/lessons`);
  const course = courses.data?.find(item => item.id === id);
  const go = useNavigate();
  const finish = useAction((lesson: any) => post(`/lessons/${lesson.id}/complete`), {
    refresh: CHANGED, done: (result: any) => result.certificate_id ? 'Course finished. Here is your certificate.' : result.xp_awarded ? `Lesson done. You earned ${result.xp_awarded} points.` : 'Lesson done.',
    onDone: (result: any) => { if (result.certificate_id) go(`/courses/${id}/certificate`); },
  });
  if (!user) return <><Cover title="Course" /><SignInFirst title="Sign in to open this course">Your lessons and progress are saved to your account.</SignInFirst></>;
  const current = lessons.data?.find(lesson => !lesson.completed)?.id;
  return <><Cover title={course?.title || 'Course'} action={course && course.progress >= 1 && <Link className="button" to={`/courses/${id}/certificate`}>See your certificate</Link>}>{course?.description}</Cover>
    <div><Link to="/courses">All courses</Link></div>
    <Loaded<any[]> from={lessons}>{list => <ol className="lessons">{list.map(lesson => <li key={lesson.id} className="panel"><details open={lesson.id === current} key={`${lesson.id}-${lesson.id === current}`}><summary><span className={`lesson-tick ${lesson.completed ? 'done' : ''}`}>{lesson.completed ? <Icon name="check" /> : null}<span className="hidden-text">{lesson.completed ? 'Done: ' : 'To do: '}</span></span><h2>{lesson.title}</h2></summary><div className="prose stack tight">{String(lesson.content).split(/\n+/).map((text, index) => <p key={index}>{text}</p>)}{!lesson.completed && <div><button type="button" className="button" disabled={finish.busy} onClick={() => finish.run(lesson)}>I have finished this lesson</button></div>}</div></details></li>)}</ol>}</Loaded>
  </>;
}

export function Certificate() {
  const { id } = useParams();
  const certificate = useData(`/courses/${id!}/certificate`);
  useTitle('Certificate');
  return <><div className="row no-print"><Link to={`/courses/${id}`}>Back to the course</Link></div><Loaded<any> from={certificate}>{value => <article className="certificate"><h1>Certificate of completion</h1><p>This is to say that</p><strong>{value.display_name}</strong><p>finished every lesson of</p><strong>{value.course_title}</strong><p>on {fullDate(value.issued_at)}, with LearnMate.</p><small>Certificate number {value.id}</small></article>}</Loaded><div className="no-print"><button type="button" className="button" onClick={() => window.print()}>Print or save as PDF</button></div></>;
}
