import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { post } from '../api/client';
import { useAction, usePages } from '../api/queries';
import { useSession } from '../app/session';
import { ReportButton } from '../components/safety';
import { ShareRoom } from '../components/ShareRoom';
import { Cover, Empty, Field, Loaded, More, Panel, SignInFirst } from '../components/ui';
import { clock, count, shortDate } from '../lib/format';

export default function Rooms() {
  const { user } = useSession();
  const rooms = usePages('/live-sessions', { live: user && 'sessions' });
  return <><Cover title="Study rooms">Work alongside up to five other people, with video if you want it.</Cover><div className="split">
    <Panel title="Coming up"><Loaded<any[]> from={rooms} empty={<Empty title="No rooms are planned yet">Plan one and send the link to a friend.</Empty>}>{list => <ul className="rows">{list.map(room => <li className="item" key={room.id}>
      <div className="room"><p className="room-date"><strong>{shortDate(room.starts_at)}</strong>{clock(room.starts_at)}</p><div className="stack tight"><h3>{room.title}</h3>{room.description && <p>{room.description}</p>}<p className="muted">Hosted by {room.is_host ? 'you' : room.host}, {room.attendee_count} of {room.capacity} places taken</p>{user && <div className="row"><ShareRoom room={room} /><ReportButton type="room" id={room.id} owner={{ id: room.host_id, name: room.host }} /></div>}</div></div>
      <Link className="button" to={`/rooms/${room.id}`}>{room.is_host ? 'Open your room' : room.my_status === 'requested' ? 'Waiting for the host' : ['accepted', 'joined'].includes(room.my_status) ? 'Go in' : 'See this room'}</Link>
    </li>)}</ul>}</Loaded><More list={rooms} />{!user && <p className="small">These rooms are for adults. If you are 13 to 17, sign in to see yours.</p>}</Panel>
    {user ? <div className="stack"><Plan /><Past /></div> : <SignInFirst title="Host or join a room">Rooms are separate for teens and adults, so you need an account.</SignInFirst>}
  </div></>;
}

function Past() {
  const rooms = usePages('/live-sessions/past');
  if (!rooms.items.length) return null;
  return <Panel title="Rooms you were in"><ul>{rooms.items.map(room => <li key={room.id}><Link className="row-button" to={`/rooms/${room.id}`}><strong>{room.title}</strong><small>{[shortDate(room.starts_at), room.has_notes && 'your notes', room.transcript_count > 0 && count(room.transcript_count, 'transcript')].filter(Boolean).join(', ')}</small></Link></li>)}</ul><More list={rooms} /></Panel>;
}

const soon = () => { const time = new Date(Date.now() + 10 * 60_000); time.setMinutes(Math.ceil(time.getMinutes() / 5) * 5, 0, 0); return new Date(time.getTime() - time.getTimezoneOffset() * 60_000).toISOString().slice(0, 16); };
function Plan() {
  const go = useNavigate();
  const [draft, setDraft] = useState({ title: '', description: '', starts: soon(), hosting_mode: 'single_host' });
  const change = (name: keyof typeof draft) => event => setDraft(value => ({ ...value, [name]: event.target.value }));
  const plan = useAction(() => post('/live-sessions', { title: draft.title, description: draft.description, hosting_mode: draft.hosting_mode, starts_at: new Date(draft.starts).toISOString(), capacity: 6 }), { done: 'Room planned. Share the link with the people you want.', refresh: ['/live-sessions'], onDone: room => go(`/rooms/${room.id}`) });
  return <Panel title="Plan a room"><form className="form" onSubmit={event => { event.preventDefault(); plan.run(); }}><Field label="Name"><input value={draft.title} onChange={change('title')} maxLength={160} required /></Field><Field label="When"><input type="datetime-local" value={draft.starts} onChange={change('starts')} required /></Field><Field label="What will you work on? (optional)"><textarea value={draft.description} onChange={change('description')} rows={2} maxLength={1000} /></Field><Field label="Who can see each other"><select value={draft.hosting_mode} onChange={change('hosting_mode')}><option value="single_host">Everyone sees the host</option><option value="multi_host">Everyone sees everyone</option></select></Field><div><button className="button" disabled={plan.busy}>Plan the room</button></div></form><p className="small">{count(6, 'person', 'people')} at most.</p></Panel>;
}
