import { useState } from 'react';
import { notify } from '../lib/notify';
import { Dialog } from './Dialog';
import { Field } from './ui';

export const roomLink = (id: string) => `${window.location.origin}/workspace/rooms/${id}`;

export function ShareRoom({ room }: { room: { id: string; title: string } }) {
  const [open, setOpen] = useState(false);
  const url = roomLink(room.id);
  const text = `Study with me on LearnMate: ${room.title}`;
  async function copy() {
    try { await navigator.clipboard.writeText(url); notify('Link copied.'); setOpen(false); }
    catch { notify('Your browser did not allow copying. Select the link and copy it yourself.', 'problem'); }
  }
  return <><button type="button" className="button quiet small" onClick={() => setOpen(true)}>Invite</button>{open && <Dialog title="Invite people" area="area-together" onClose={() => setOpen(false)}><p>Anyone with this link can ask to come in. The host decides who joins.</p><Field label="Link to this room"><input readOnly value={url} onFocus={event => event.currentTarget.select()} /></Field><div className="row"><button type="button" className="button" onClick={copy}>Copy link</button><a className="button quiet" href={`https://wa.me/?text=${encodeURIComponent(`${text}\n${url}`)}`} target="_blank" rel="noopener noreferrer">Send with WhatsApp</a>{'share' in navigator && <button type="button" className="button quiet" onClick={() => navigator.share({ title: 'LearnMate', text, url }).catch(() => {})}>Other apps</button>}</div></Dialog>}</>;
}
