import { Link, useNavigate, useParams } from 'react-router';
import { Cover, Panel, Tabs } from '../components/ui';
import { STORIES } from '../lib/stories';

export default function Journeys() {
  const { id } = useParams();
  const go = useNavigate();
  const story = STORIES.find(item => item.id === id) || STORIES[0];
  return <><Cover title="Learner stories">Four kinds of learner we had in mind, and a way through LearnMate for each.</Cover>
    <Tabs label="Stories" value={story.id} options={STORIES.map(item => [item.id, item.name] as const)} onChange={key => go(`/journeys/${key}`, { replace: true })} />
    <Panel title={story.name} note={`Needs: ${story.need}`}><ol className="journey">{story.steps.map(step => <li key={step.title}><h3>{step.title}</h3><p>{step.text}</p>{step.links && <p className="row">{step.links.map(([to, label]) => <Link key={label} to={to}>{label}</Link>)}</p>}</li>)}</ol></Panel>
    <p className="small">The team wrote these from its research. They show what LearnMate is designed to do, not results we have measured.</p>
  </>;
}
