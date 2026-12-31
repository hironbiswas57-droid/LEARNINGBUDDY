import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError, get, post, put } from '../api/client';
import { useLive } from '../api/live';
import { useAction, useData, useDebounced, usePages, useRefresh } from '../api/queries';
import { useSession, useUser } from '../app/session';
import { Confirm } from '../components/Dialog';
import { Icon } from '../components/Icon';
import { ShareRoom } from '../components/ShareRoom';
import { Cover, Empty, Loading, Panel, SignInFirst } from '../components/ui';
import { Call, connected } from '../lib/call';
import RoomTools from './RoomTools';
import { downloadTranscript } from '../lib/roomDocuments';
import { dateAndTime, when } from '../lib/format';
import { notify } from '../lib/notify';

/** The address people are invited with. It shows the right step: ask to come in, wait, or go in. */
export default function RoomPage() {
  const { id = '' } = useParams();
  const { user } = useSession();
  const rooms = usePages('/live-sessions', { live: user && 'sessions' });
  const room = rooms.items.find(item => item.id === id);
  const { more } = rooms;
  useEffect(() => { if (rooms.data && !room && more && !rooms.isFetchingNextPage) more(); }, [rooms.data, room, more, rooms.isFetchingNextPage]);
  // A copy, so a refresh of the list cannot interrupt a call.
  const [entered, setEntered] = useState<{ room: any; cursor: number } | null>(null);
  const refresh = useRefresh();
  const enter = useAction(() => post(`/live-sessions/${id}/enter`), { onDone: ({ cursor }) => { setEntered({ room, cursor }); refresh('/live-sessions'); } });
  const ask = useAction(() => post(`/live-sessions/${id}/join`), { refresh: ['/live-sessions'], done: ({ status }) => status === 'requested' ? 'The host has been asked to let you in.' : 'You can go in.' });
  const left = useCallback(() => { setEntered(null); refresh('/live-sessions'); }, [refresh]);
  const searching = rooms.isPending || rooms.hasNextPage;
  const record = useData(user && !entered && (room ? room.my_status === 'left' : !searching) && `/live-sessions/${id}/record`);
  if (!user) return <><Cover title="You are invited to a study room" /><SignInFirst title="Sign in to ask to join">Then you will come straight back to this room.</SignInFirst></>;
  if (entered) return <Inside room={entered.room} from={entered.cursor} onLeft={left} />;
  return <><Cover title={room?.title || record.data?.title || 'Study room'}>{room ? `Hosted by ${room.is_host ? 'you' : room.host}, ${dateAndTime(room.starts_at)}` : record.data && dateAndTime(record.data.starts_at)}</Cover><div><Link to="/rooms">All study rooms</Link></div>
    <Panel>{!room ? searching || record.isLoading ? <Loading /> : record.data ? <Empty title="This room has ended" action={<Link className="button quiet" to="/rooms">See other rooms</Link>}>What you kept from it is below.</Empty> : <Empty title="This room is not available" action={<Link className="button" to="/rooms">See other rooms</Link>}>It may have ended, or it may be for a different age group.</Empty>
      : room.is_host || ['accepted', 'joined'].includes(room.my_status) ? <Empty title={room.is_host ? 'Ready when you are' : 'You can go in'} action={<div className="row"><button type="button" className="button" disabled={enter.busy} onClick={() => enter.run()}>Go in</button><ShareRoom room={room} /></div>}>Your camera and microphone stay off until you turn them on.</Empty>
        : room.my_status === 'requested' ? <Empty title="Waiting for the host">Keep this page open. It changes when they let you in.</Empty>
          : <Empty title={room.my_status === 'declined' ? 'The host did not let you in this time' : room.my_status === 'left' ? 'You left this room' : 'Ask to join'} action={<button type="button" className="button" disabled={ask.busy} onClick={() => ask.run()}>{room.my_status === 'left' ? 'Ask to join again' : 'Ask to join'}</button>}>{room.description || 'The host decides who comes in.'}</Empty>}</Panel>
    {record.data && <Kept record={record.data} />}
  </>;
}

/** What someone keeps after a room: their own notes, and transcripts saved while they were there. */
function Kept({ record }: { record: any }) {
  return <div className="split even"><Panel title="Your notes">{record.notes ? <p className="written prose">{record.notes}</p> : <p className="muted">You did not write any notes in this room.</p>}</Panel>
    <Panel title="Transcripts">{record.transcripts.length ? <ul className="rows">{record.transcripts.map(item => <li key={item.id}><p className="written">{item.transcript}</p><small>{when(item.created_at)}</small><div className="row">{(['docx','pdf'] as const).map(format => <button key={format} className="button quiet small" onClick={() => downloadTranscript(record.title || 'LearnMate transcript',item.transcript,format)}>Download {format.toUpperCase()}</button>)}</div></li>)}</ul> : <p className="muted">No transcript was saved while you were there.</p>}</Panel></div>;
}

type Media = 'off' | 'starting' | 'on';
function Inside({ room, from, onLeft }: { room: any; from: number; onLeft: () => void }) {
  const me = useUser();
  const path = `/live-sessions/${room.id}` as const;
  const [state, setState] = useState<any>(null);
  const [streams, setStreams] = useState<Record<string, MediaStream>>({});
  const [links, setLinks] = useState<Record<string, string>>({});
  const [media, setMedia] = useState<Media>('off');
  const [local, setLocal] = useState<MediaStream | null>(null);
  const [on, setOn] = useState({ audio: true, video: true });
  const [screen, setScreen] = useState<MediaStream | null>(null);
  const cursor = useRef(from);
  const call = useRef<Call | null>(null);
  const roomData = useRef<(id: string, data: any) => void>(() => {});
  const sendRoomData = useCallback((data: any) => { call.current?.sendRoomData(data); }, []);
  const gone = useRef(false);
  const mediaRef = useRef<{ local: MediaStream | null; screen: MediaStream | null }>({ local: null, screen: null });
  useEffect(() => { mediaRef.current = { local, screen }; }, [local, screen]);

  const stop = useCallback(() => {
    gone.current = true;
    call.current?.close();
    Object.values(mediaRef.current).forEach(stream => stream?.getTracks().forEach(track => track.stop()));
  }, []);

  // One pass at a time, and signals in order. A change during a pass leads to one more pass.
  const running = useRef(false);
  const again = useRef(false);
  const sync = useCallback(async () => {
    if (gone.current || !call.current) return;
    if (running.current) { again.current = true; return; }
    running.current = true;
    try {
      do {
        again.current = false;
        const next = await get(`${path}/room-state?after=${cursor.current}`);
        if (gone.current) return;
        cursor.current = Math.max(cursor.current, next.cursor || 0);
        setState(next);
        const joined = next.participants.filter(person => person.status === 'joined').map(person => person.id);
        for (const signal of next.signals) await call.current.receive(signal).catch(() => {});
        call.current.follow(connected(me.id, next.host_id, next.hosting_mode, joined));
        if (next.signals.length >= 80) again.current = true;
      } while (again.current);
    } catch (error) {
      if (gone.current) return;
      if (error instanceof ApiError && [403, 404].includes(error.status)) { stop(); notify('This room has closed, or you are no longer in it.'); onLeft(); }
    } finally { running.current = false; }
  }, [path, me.id, onLeft, stop]);

  useEffect(() => {
    gone.current = false;
    let cancelled = false;
    get('/live-sessions/ice-config').then(config => config.ice_servers, () => [{ urls: 'stun:stun.l.google.com:19302' }]).then(iceServers => {
      if (cancelled) return;
      call.current = new Call({ me: me.id, iceServers, send: (to, type, payload) => post(`${path}/signals`, { recipient_id: to, signal_type: type, payload }), onRoomData: (id, data) => roomData.current(id, data), onChange: (now, states) => { setStreams(now); setLinks(states); } });
      if (mediaRef.current.local) call.current.share(mediaRef.current.local);
      sync();
    });
    return () => { cancelled = true; stop(); call.current = null; };
  }, [path, me.id, sync, stop]);
  useLive(`session:${room.id}`, sync, { fast: 1600, slow: 15000 });

  async function start() {
    setMedia('starting');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: true })
        .catch(error => { if (['NotFoundError', 'NotReadableError', 'OverconstrainedError'].includes(error.name)) return navigator.mediaDevices.getUserMedia({ audio: true }); throw error; });
      if (gone.current) return stream.getTracks().forEach(track => track.stop());
      setLocal(stream); setMedia('on'); setOn({ audio: true, video: stream.getVideoTracks().length > 0 });
      call.current?.share(stream);
    } catch (error) {
      setMedia('off');
      notify((error as Error).name === 'NotAllowedError' ? 'Your browser is blocking the camera and microphone. Allow them in the address bar, then try again.' : 'No camera or microphone was found. You can still listen and watch.', 'problem');
    }
  }
  const toggle = (kind: 'audio' | 'video') => { local!.getTracks().filter(track => track.kind === kind).forEach(track => { track.enabled = !on[kind]; }); setOn({ ...on, [kind]: !on[kind] }); };
  const stopScreen = async () => { mediaRef.current.screen?.getTracks().forEach(track => track.stop()); setScreen(null); await call.current?.showVideo(local?.getVideoTracks()[0] || null); };
  async function shareScreen() {
    if (screen) return stopScreen();
    try {
      const display = await navigator.mediaDevices.getDisplayMedia({ video: true });
      display.getVideoTracks()[0].onended = stopScreen;
      setScreen(display);
      if (!local) call.current?.share(display);
      else await call.current?.showVideo(display.getVideoTracks()[0]);
    } catch { /* They closed the browser's own chooser. */ }
  }
  const leave = useAction(async (all: boolean) => post(all ? `${path}/end` : `${path}/leave`), { onDone: () => { stop(); onLeft(); }, refresh: ['/live-sessions'] });
  const decide = useAction((person: string, decision: string) => post(`${path}/participants/${person}/decision`, { decision }), { onDone: sync });

  const people: any[] = state?.participants || [];
  const isHost = room.host_id === me.id;
  const waiting = people.filter(person => person.status === 'requested');
  const joined = people.filter(person => person.status === 'joined');
  // The host may be talking or on another tab, so say who is waiting there too.
  const told = useRef(new Set<string>());
  useEffect(() => {
    if (!isHost) return;
    waiting.filter(person => !told.current.has(person.id)).forEach(person => notify(`${person.display_name} wants to come in.`));
    told.current = new Set(waiting.map(person => person.id));
  });
  const [ending, setEnding] = useState(false);
  const name = (id: string) => people.find(person => person.id === id)?.display_name || 'Learner';
  return <><Cover title={room.title} tab={`${isHost && waiting.length ? `(${waiting.length} waiting) ` : ''}In ${room.title}`} />
    {isHost && waiting.length > 0 && <div className="hint" role="status"><h2>{waiting.length === 1 ? 'Someone wants to come in' : `${waiting.length} people want to come in`}</h2><ul className="rows">{waiting.map(person => <li className="item" key={person.id}><span>{person.display_name}</span><div className="row"><button type="button" className="button small" disabled={decide.busy} onClick={() => decide.run(person.id, 'accept')}>Let in<span className="hidden-text"> {person.display_name}</span></button><button type="button" className="button quiet small" disabled={decide.busy} onClick={() => decide.run(person.id, 'decline')}>Not now<span className="hidden-text">, {person.display_name}</span></button></div></li>)}</ul></div>}
    <section className="stage" aria-label="Video">
      <div className="tiles">
        {local || screen ? <Tile stream={(screen || local)!} label={screen ? 'Your screen' : 'You'} muted mirrored={!screen} dark={!screen && !on.video} /> : <div className="tile off empty-tile"><p>Your camera is off</p></div>}
        {Object.entries(streams).map(([id, stream]) => <Tile key={id} stream={stream} label={name(id)} note={links[id] === 'connected' ? '' : 'Reconnecting…'} />)}
      </div>
      <div className="controls">
        {media === 'on' ? <><button type="button" className="button quiet" aria-pressed={!on.audio} onClick={() => toggle('audio')}><Icon name="mic" />{on.audio ? 'Mute' : 'Unmute'}</button>{!!local?.getVideoTracks().length && <button type="button" className="button quiet" aria-pressed={!on.video} onClick={() => toggle('video')}><Icon name="camera" />{on.video ? 'Camera off' : 'Camera on'}</button>}</> : <button type="button" className="button" disabled={media === 'starting'} onClick={start}><Icon name="camera" />{media === 'starting' ? 'Starting…' : 'Turn on camera and microphone'}</button>}
        {'getDisplayMedia' in (navigator.mediaDevices || {}) && <button type="button" className="button quiet" aria-pressed={!!screen} onClick={shareScreen}><Icon name="screen" />{screen ? 'Stop sharing' : 'Share screen'}</button>}
        <button type="button" className="button danger" disabled={leave.busy} onClick={() => leave.run(false)}>Leave</button>
        {isHost && <button type="button" className="button danger" disabled={leave.busy} onClick={() => setEnding(true)}>End for everyone</button>}
      </div>
    </section>
    <div className="split even"><Notes path={path} /><Panel title="In the room" action={<ShareRoom room={room} />}><ul className="rows">{joined.map(person => <li key={person.id}>{person.display_name}{person.id === me.id && ' (you)'}{person.id === room.host_id && <> <span className="tag">Host</span></>}</li>)}</ul></Panel></div>
    <RoomTools receive={roomData} send={sendRoomData} local={local} screen={screen} streams={streams} />
    <Transcript path={path} state={state} me={me.id} onChange={sync} />
    {ending && <Confirm title="End this room for everyone?" action="End the room" busy={leave.busy} onConfirm={() => leave.run(true)} onClose={() => setEnding(false)}><p>Everyone leaves, and nobody can come back in. Each person keeps their own notes. To step out yourself, choose Leave instead.</p></Confirm>}
  </>;
}

function Tile({ stream, label, note, muted, mirrored, dark }: { stream: MediaStream; label: string; note?: string; muted?: boolean; mirrored?: boolean; dark?: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => { if (ref.current) ref.current.srcObject = stream; }, [stream]);
  return <figure className={`tile ${dark ? 'off' : ''} ${mirrored ? 'mirrored' : ''}`}><video ref={ref} autoPlay playsInline muted={muted} /><figcaption>{label}{note && <span role="status"> {note}</span>}</figcaption></figure>;
}

/** Notes save themselves, and once more when the room closes or ends. */
function Notes({ path }: { path: `/live-sessions/${string}` }) {
  const saved = useData(`${path}/notes`);
  const refresh = useRefresh();
  const [text, setText] = useState<string | null>(null);
  const [state, setState] = useState<'' | 'saving' | 'saved' | 'failed'>('');
  const latest = useRef<string | null>(null);
  const stored = useRef<string | null>(null);
  const keep = useCallback(async () => {
    const value = latest.current;
    if (value === null || value === stored.current) return;
    setState('saving');
    try {
      await put(`${path}/notes`, { notes: value });
      stored.current = value;
      setState(latest.current === value ? 'saved' : 'saving');
    } catch { setState('failed'); }
  }, [path]);
  const settled = useDebounced(text, 1200);
  useEffect(() => { if (settled !== null) keep(); }, [settled, keep]);
  useEffect(() => () => { keep().then(() => refresh(`${path}/notes`, `${path}/record`, '/live-sessions/past')); }, [keep, refresh, path]);
  return <Panel title="Your notes" note="Only you can see these."><div className="form"><label><span className="hidden-text">Your notes</span><textarea rows={5} value={text ?? (saved.data?.notes || '')} onChange={event => { latest.current = event.target.value; setText(event.target.value); }} disabled={saved.isPending} maxLength={12000} /></label>
    <small role="status">{state === 'failed' ? <>Not saved yet. <button type="button" className="link" onClick={() => keep()}>Try again</button></> : { '': 'They save as you type.', saving: 'Saving…', saved: 'Saved.' }[state]}</small></div></Panel>;
}

function Transcript({ path, state, me, onChange }: { path: `/live-sessions/${string}`; state: any; me: string; onChange: () => void }) {
  const [text, setText] = useState('');
  const [listening, setListening] = useState(false);
  const speech = useRef<any>(null);
  const allowed = !!state?.transcript_allowed;
  const agreed = !!state?.participants.find(person => person.id === me)?.transcript_consent;
  useEffect(() => { if (!allowed) speech.current?.stop(); }, [allowed]);
  useEffect(() => () => speech.current?.stop(), []);
  const [choice, setChoice] = useState<boolean | null>(null); // Shown at once, before the server confirms it.
  const consent = useAction((granted: boolean) => { setChoice(granted); if (!granted) speech.current?.stop(); return post(`${path}/consent`, { granted }); }, { onDone: onChange, onError: error => { setChoice(null); notify(error.message, 'problem'); } });
  const save = useAction(() => post(`${path}/transcripts`, { transcript: text.trim() }), { done: 'Transcript saved for everyone who has been in the room.', onDone: () => { setText(''); onChange(); } });
  function listen() {
    if (listening) return speech.current?.stop();
    const Speech = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!Speech) return notify('This browser cannot turn speech into text. You can type the transcript instead.', 'problem');
    const recognition = Object.assign(new Speech(), { continuous: true });
    recognition.onresult = event => { const heard = [...event.results].slice(event.resultIndex).filter(result => result.isFinal).map(result => result[0].transcript.trim()).join(' '); if (heard) setText(old => `${old} ${heard}`.trim()); };
    recognition.onend = () => setListening(false);
    speech.current = recognition;
    recognition.start();
    setListening(true);
    return undefined;
  }
  return <details className="panel disclosure"><summary>Transcript</summary><div className="stack">
    <label className="check"><input type="checkbox" checked={choice ?? agreed} disabled={consent.busy} onChange={event => consent.run(event.target.checked)} /><span>I agree to being included in a transcript of this room<small role="status">{allowed ? 'Everyone has agreed, so a transcript can start.' : 'A transcript can only start once everyone who has been in the room agrees.'}</small></span></label>
    {allowed && <><div><button type="button" className="button quiet" aria-pressed={listening} onClick={listen}><Icon name="mic" />{listening ? 'Stop listening' : 'Turn my speech into text'}</button></div><label className="field"><span>Transcript</span><textarea value={text} onChange={event => setText(event.target.value)} maxLength={30000} /><small>Your browser may send your voice to its own speech service.</small></label><div><button type="button" className="button" disabled={!text.trim() || save.busy} onClick={() => save.run()}>Save transcript</button></div></>}
    {text.trim() && <div className="row">{(['docx','pdf'] as const).map(format => <button key={format} className="button quiet small" onClick={() => downloadTranscript('LearnMate transcript',text,format)}>Download {format.toUpperCase()}</button>)}</div>}
    {state?.transcripts?.length > 0 && <ul className="rows">{state.transcripts.map(item => <li key={item.id}><p className="written">{item.transcript}</p><small>{when(item.created_at)}</small><div className="row">{(['docx','pdf'] as const).map(format => <button key={format} className="button quiet small" onClick={() => downloadTranscript('LearnMate transcript',item.transcript,format)}>Download {format.toUpperCase()}</button>)}</div></li>)}</ul>}
  </div></details>;
}


