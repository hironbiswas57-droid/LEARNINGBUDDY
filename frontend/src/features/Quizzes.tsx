import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { post } from '../api/client';
import { useAction, useData, usePages } from '../api/queries';
import { useSession } from '../app/session';
import { SourcePicker } from '../components/SourcePicker';
import { Cover, Empty, Field, Loaded, More, Panel, SignInFirst, useReveal } from '../components/ui';
import { count } from '../lib/format';

export default function Quizzes() {
  const { user } = useSession();
  const quizzes = usePages('/learning/quizzes');
  return <><Cover title="Quizzes">Trying to remember something is one of the best ways to learn it.</Cover><div className="split">
    <Panel title="Choose a quiz"><Loaded<any[]> from={quizzes} empty={<Empty title="No quizzes yet">Make the first one from your notes.</Empty>}>{list => <ul className="rows">{list.map(quiz => <li className="item" key={quiz.id}><div><h3>{quiz.title}</h3><p className="muted">{count(quiz.question_count, 'question')}</p></div><Link className="button" to={`/quizzes/${quiz.id}`}>Start<span className="hidden-text"> {quiz.title}</span></Link></li>)}</ul>}</Loaded><More list={quizzes} /></Panel>
    {user ? <Make /> : <SignInFirst title="Make a quiz from your notes">Sign in to turn your own notes into questions that only you can see.</SignInFirst>}
  </div></>;
}

function Make() {
  const go = useNavigate();
  const [title, setTitle] = useState('');
  const [notes, setNotes] = useState('');
  const make = useAction(() => post('/learning/quizzes/generate', { title, notes }), { refresh: ['/learning/quizzes'], done: quiz => quiz.method === 'ai' ? 'Quiz ready. Each question points to a line in your notes.' : 'Quiz made from sentences in your notes.', onDone: quiz => go(`/quizzes/${quiz.id}`) });
  return <Panel title="Make one from your notes"><form className="form" onSubmit={event => { event.preventDefault(); make.run(); }}><Field label="Title"><input value={title} onChange={event => setTitle(event.target.value)} maxLength={180} required /></Field><Field label="Notes" hint="At least 80 characters. Questions are only as right as your notes."><textarea rows={7} value={notes} onChange={event => setNotes(event.target.value)} minLength={80} maxLength={12000} required /></Field><SourcePicker onLoad={item => { const more = item.structured_content || {}; setTitle(`${item.title} review`); setNotes([item.summary, item.explanation, more.equations, more.worked_examples].flat().filter(text => typeof text === 'string' && text).join('\n\n').slice(0, 12000)); }} /><div><button className="button" disabled={make.busy}>{make.busy ? 'Writing questions…' : 'Make the quiz'}</button></div></form></Panel>;
}

export function QuizPage() {
  const { id } = useParams();
  const quizzes = usePages('/learning/quizzes');
  const questions = useData<any[]>(`/learning/quizzes/${id!}/questions`);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<any>(null);
  const [top, reveal] = useReveal<HTMLDivElement>();
  const check = useAction(() => post(`/learning/quizzes/${id!}/attempts`, { responses: answers }), { onDone: value => { setResult(value); reveal(); } });
  const title = quizzes.items.find(item => item.id === id)?.title || 'Quiz';
  const left = (questions.data?.length || 0) - Object.keys(answers).length;
  return <><Cover title={title} /><div><Link to="/quizzes">All quizzes</Link></div>
    <div ref={top}>{result ? <Panel title={`${result.correct} out of ${result.total}`} note={result.score >= 80 ? 'You know this well. Come back in a few days to see if it stuck.' : 'Read the explanations below, then try again.'} action={<button type="button" className="button" onClick={() => { setResult(null); setAnswers({}); reveal(); }}>Try again</button>}>
      <ol className="rows">{result.review.map(item => <li className="stack tight" key={item.question_id}><span className={`tag ${item.correct ? 'good' : 'bad'}`} style={{ justifySelf: 'start' }}>{item.correct ? 'Right' : 'Not quite'}</span><h3>{item.prompt}</h3>{!item.correct && item.response && <p>You chose: {item.response}</p>}<p><strong>Answer:</strong> {item.answer}</p><p>{item.explanation}</p>{item.source_quote && !item.explanation.includes(item.source_quote) && <blockquote className="quote">{item.source_quote}</blockquote>}</li>)}</ol>
    </Panel> : <Panel><Loaded<any[]> from={questions} empty={<Empty title="This quiz has no questions" />}>{list => <form className="form quiz" onSubmit={event => { event.preventDefault(); check.run(); }}>{list.map((question, index) => <fieldset className="choices" key={question.id}><legend>{index + 1}. {question.prompt}</legend>{question.options.map(option => <label className="choice" key={option}><input type="radio" name={question.id} required checked={answers[question.id] === option} onChange={() => setAnswers(value => ({ ...value, [question.id]: option }))} /><span>{option}</span></label>)}</fieldset>)}<div className="row"><button className="button" disabled={check.busy}>Check my answers</button>{left > 0 && <span className="muted">{count(left, 'question')} left</span>}</div></form>}</Loaded></Panel>}</div>
  </>;
}
