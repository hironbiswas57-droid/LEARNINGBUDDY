import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { post } from '../api/client';
import { useAction, usePages } from '../api/queries';
import { useUser } from '../app/session';
import { when } from '../lib/format';
import { Icon } from './Icon';
import { ReportButton, type Target } from './safety';
import { Loaded, More } from './ui';

type Props = {
  label: string; path: string; topic: string; type: Target; maxLength: number; placeholder: string;
  renderBody?: (message: any) => ReactNode; onPerson?: (id: string) => void; tools?: ReactNode;
  /** Runs before sending and returns the ids of uploaded files. */
  attach?: () => Promise<string[]>; onSent?: () => void; canSendEmpty?: boolean;
};

/** Messages with the newest at the bottom. New ones keep the view at the end unless someone has scrolled up to read. */
export function Chat({ label, path, topic, type, maxLength, placeholder, renderBody, onPerson, tools, attach, onSent, canSendEmpty }: Props) {
  const user = useUser();
  const list = usePages(path as any, { older: true, live: topic });
  const [body, setBody] = useState('');
  const feed = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const height = useRef(0);
  const last = list.items.at(-1)?.id;
  const first = list.items[0]?.id;
  useLayoutEffect(() => { if (following.current && feed.current) feed.current.scrollTop = feed.current.scrollHeight; }, [last]);
  // Earlier messages are added above, so move down by the same amount to keep the reader's place.
  useLayoutEffect(() => {
    const box = feed.current;
    if (!box) return;
    if (!following.current && height.current) box.scrollTop += box.scrollHeight - height.current;
    height.current = box.scrollHeight;
  }, [first]);
  useEffect(() => { if (feed.current) height.current = feed.current.scrollHeight; });
  const send = useAction(async (text: string) => post(path as any, { body: text.trim(), ...(attach ? { attachments: await attach() } : {}) } as any), { onDone: () => { following.current = true; onSent?.(); }, undo: text => setBody(now => now || text), refresh: [path] });
  const submit = () => { if (send.busy || (!body.trim() && !canSendEmpty)) return; send.run(body); setBody(''); };
  return <section className="chat panel" aria-label={label}>
    <div className="chat-feed" ref={feed} tabIndex={0} role="log" aria-label={label} onScroll={event => { const box = event.currentTarget; following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 60; }}>
      <Loaded<any[]> from={list} empty={<p className="muted">No messages yet. Say what you are working on.</p>}>{items => <><More list={list}>Show earlier messages</More>{items.map(item => {
        const author = item.user_id || item.sender_id;
        return <article key={item.id} className={`message ${author === user.id ? 'mine' : ''}`}>
          <header>{onPerson ? <button type="button" className="link" onClick={() => onPerson(author)}>{item.display_name}</button> : <strong>{item.display_name}</strong>}<small>{when(item.created_at)}</small></header>
          {renderBody ? renderBody(item) : <p>{item.body}</p>}
          <ReportButton type={type} id={item.id} owner={{ id: author, name: item.display_name }} />
        </article>;
      })}</>}</Loaded>
    </div>
    <form className="compose" onSubmit={event => { event.preventDefault(); submit(); }}>
      <label><span className="hidden-text">{placeholder}</span><textarea rows={1} value={body} onChange={event => setBody(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form!.requestSubmit(); } }} maxLength={maxLength} placeholder={placeholder} /></label>
      <button className="button" disabled={send.busy || (!body.trim() && !canSendEmpty)}><Icon name="send" />{send.busy ? 'Sending…' : 'Send'}</button>
      {tools}
    </form>
    <small>Messages are kept and can be reported. Leave out phone numbers, emails and social accounts.</small>
  </section>;
}
