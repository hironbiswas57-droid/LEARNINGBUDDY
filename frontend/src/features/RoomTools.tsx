import { useEffect, useRef, useState, type PointerEvent, type RefObject } from 'react';
import { downloadBlob } from '../lib/roomDocuments';

type Point = [number, number];
type Stroke = { id: string; color: string; points: Point[] };
type Message = { type: string; stroke?: Stroke; active?: boolean };
type Props = {
  receive: RefObject<(id: string, message: Message) => void>;
  send: (message: Message) => void;
  local: MediaStream | null;
  screen: MediaStream | null;
  streams: Record<string, MediaStream>;
};

export default function RoomTools({ receive, send, local, screen, streams }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const strokes = useRef<Stroke[]>([]);
  const drawing = useRef<Stroke | null>(null);
  const [revision, revise] = useState(0);
  const [color, setColor] = useState('#263b50');
  const [recorders, setRecorders] = useState<string[]>([]);
  const [agreed, setAgreed] = useState(false);
  const [recording, setRecording] = useState(false);
  const [message, setMessage] = useState('');
  const recordingRef = useRef<MediaRecorder | null>(null);
  const cleanupRef = useRef<() => void>(() => {});
  const streamsRef = useRef({ local, screen, streams });
  useEffect(() => { streamsRef.current = { local, screen, streams }; }, [local, screen, streams]);
  const refresh = () => revise(n => n + 1);

  useEffect(() => {
    receive.current = (id, data) => {
      if (data.type === 'board-request') {
        for (const stroke of strokes.current) send({ type: 'board-stroke', stroke });
        if (recordingRef.current?.state === 'recording') send({type:'recording',active:true});
      } else if (data.type === 'board-stroke' && data.stroke?.points && !strokes.current.some(s => s.id === data.stroke!.id)) {
        strokes.current = [...strokes.current, data.stroke].slice(-500); refresh();
      } else if (data.type === 'board-clear') { strokes.current = []; refresh(); }
      else if (data.type === 'board-undo') { strokes.current = strokes.current.slice(0,-1); refresh(); }
      else if (data.type === 'recording') setRecorders(old => data.active ? [...new Set([...old,id])] : old.filter(x => x !== id));
    };
    return () => { receive.current = () => {}; };
  }, [receive, send]);
  useEffect(() => () => { if (recordingRef.current?.state === 'recording') recordingRef.current.stop(); cleanupRef.current(); }, []);
  useEffect(() => {
    const ctx = canvas.current?.getContext('2d'); if (!ctx) return;
    const { width, height } = ctx.canvas;
    ctx.fillStyle = 'white'; ctx.fillRect(0,0,width,height);
    for (const s of [...strokes.current, ...(drawing.current ? [drawing.current] : [])]) {
      if (!s.points.length) continue;
      ctx.strokeStyle = s.color; ctx.lineWidth = 3; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      ctx.beginPath(); ctx.moveTo(s.points[0][0]*width,s.points[0][1]*height);
      for (const [x,y] of s.points.slice(1)) ctx.lineTo(x*width,y*height);
      if (s.points.length === 1) ctx.lineTo(s.points[0][0]*width+.1,s.points[0][1]*height);
      ctx.stroke();
    }
  }, [revision]);
  function point(e: PointerEvent<HTMLCanvasElement>): Point {
    const r = e.currentTarget.getBoundingClientRect();
    return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))];
  }
  function finish() {
    const stroke = drawing.current; if (!stroke) return;
    drawing.current = null; strokes.current = [...strokes.current,stroke].slice(-500);
    refresh(); send({type:'board-stroke',stroke});
  }
  function record() {
    if (!agreed || !window.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) {
      setMessage('Recording is unavailable or agreement is missing.'); return;
    }
    let context: AudioContext | null = null, frame = 0, output: MediaStream | null = null;
    try {
      const c = document.createElement('canvas'); c.width = 1280; c.height = 720;
      const ctx = c.getContext('2d')!;
      context = new AudioContext(); const dest = context.createMediaStreamDestination();
      const sources = new Map<MediaStream, MediaStreamAudioSourceNode>();
      const videos = new Map<MediaStream, HTMLVideoElement>();
      const draw = () => {
        const current = streamsRef.current;
        const audio = [current.local,...Object.values(current.streams)].filter((s): s is MediaStream => !!s && !!s.getAudioTracks().length);
        for (const [s,node] of sources) if (!audio.includes(s)) { node.disconnect(); sources.delete(s); }
        for (const s of audio) if (!sources.has(s)) { const node = context!.createMediaStreamSource(s); node.connect(dest); sources.set(s,node); }
        const pictures = [current.screen || current.local,...Object.values(current.streams)].filter((s): s is MediaStream => !!s);
        for (const [s,v] of videos) if (!pictures.includes(s)) { v.srcObject = null; videos.delete(s); }
        ctx.fillStyle = '#263b50'; ctx.fillRect(0,0,c.width,c.height);
        const cols = Math.max(1,Math.ceil(Math.sqrt(pictures.length))), rows = Math.max(1,Math.ceil(pictures.length/cols));
        pictures.forEach((s,i) => {
          let v = videos.get(s);
          if (!v) { v = document.createElement('video'); v.muted = true; v.playsInline = true; v.srcObject = s; v.play().catch(() => {}); videos.set(s,v); }
          if (v.readyState >= 2) ctx.drawImage(v,(i%cols)*c.width/cols,Math.floor(i/cols)*c.height/rows,c.width/cols,c.height/rows);
        });
        frame = requestAnimationFrame(draw);
      };
      draw(); output = new MediaStream([...c.captureStream(25).getVideoTracks(),...dest.stream.getAudioTracks()]);
      const mime = ['video/webm;codecs=vp8,opus','video/webm','video/mp4'].find(t => MediaRecorder.isTypeSupported(t));
      const recorder = new MediaRecorder(output,mime ? {mimeType:mime} : undefined), chunks: Blob[] = [];
      const close = () => {
        cancelAnimationFrame(frame); output?.getTracks().forEach(t => t.stop());
        sources.forEach(n => n.disconnect()); videos.forEach(v => { v.srcObject = null; });
        if (context?.state !== 'closed') context?.close().catch(() => {});
      };
      cleanupRef.current = close;
      recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = () => {
        close(); recordingRef.current = null; setRecording(false); send({type:'recording',active:false});
        if (chunks.length) downloadBlob(new Blob(chunks,{type:recorder.mimeType}), 'learnmate-room.' + (recorder.mimeType.includes('mp4') ? 'mp4' : 'webm'));
      };
      recorder.start(1000); recordingRef.current = recorder; setRecording(true); setMessage(''); send({type:'recording',active:true});
    } catch { cancelAnimationFrame(frame); output?.getTracks().forEach(t => t.stop()); context?.close().catch(() => {}); setMessage('Recording could not start in this browser.'); }
  }
  return <>
    <details className="panel disclosure"><summary>Shared whiteboard</summary><div className="stack">
      <p>Draw together with a mouse, pen or touch. The board lasts for this room visit.</p>
      <div className="row"><label>Pen colour <input type="color" value={color} onChange={e => setColor(e.target.value)} /></label>
        <button className="button quiet" onClick={() => { strokes.current = strokes.current.slice(0,-1); refresh(); send({type:'board-undo'}); }}>Undo</button>
        <button className="button quiet" onClick={() => { strokes.current = []; refresh(); send({type:'board-clear'}); }}>Clear</button>
        <button className="button quiet" onClick={() => canvas.current?.toBlob(b => b && downloadBlob(b,'learnmate-whiteboard.png'))}>Save image</button>
      </div>
      <canvas ref={canvas} width={1200} height={540} aria-label="Shared drawing surface"
        style={{width:'100%',height:'auto',background:'white',border:'1px solid #9aa9b7',borderRadius:8,touchAction:'none'}}
        onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); drawing.current = {id:crypto.randomUUID(),color,points:[point(e)]}; refresh(); }}
        onPointerMove={e => { if (drawing.current && drawing.current.points.length < 300) { drawing.current.points.push(point(e)); refresh(); } }}
        onPointerUp={finish} onPointerCancel={finish} />
    </div></details>
    <details className="panel disclosure"><summary>Meeting recording</summary><div className="stack">
      <p>Record the visible call and its audio to a file on this device. Ask everyone for agreement first.</p>
      <label className="check"><input type="checkbox" checked={agreed} onChange={e => setAgreed(e.target.checked)} /> Everyone agrees to recording</label>
      {(recording || recorders.length > 0) && <p role="status">● Recording in progress</p>}
      <div className="row"><button className="button" disabled={!agreed || recording} onClick={record}>Start recording</button>
        <button className="button quiet" disabled={!recording} onClick={() => recordingRef.current?.stop()}>Stop and download</button></div>
      {message && <p role="status">{message}</p>}
    </div></details>
  </>;
}

