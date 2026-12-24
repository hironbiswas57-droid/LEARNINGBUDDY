import { useState } from 'react';
import { post } from '../api/client';
import { useAction, useData } from '../api/queries';
import { Cover, External, Field, Panel } from '../components/ui';

export default function Feedback() {
  const { data: config } = useData('/integrations/public-config');
  const [draft, setDraft] = useState({ category: 'idea', rating: 5, message: '', share_with_team: false });
  const [sent, setSent] = useState(false);
  const send = useAction(() => post('/feedback', draft), { onDone: () => { setSent(true); setDraft(value => ({ ...value, message: '' })); } });
  return <><Cover title="Send feedback">Tell us what helped, what got in the way, and what is missing.</Cover>
    <Panel>{sent ? <div className="stack tight" role="status"><h2>Thank you. Your note is saved.</h2><p>We read every one.</p><div><button type="button" className="button quiet" onClick={() => setSent(false)}>Send another</button></div></div> : <form className="form prose" onSubmit={event => { event.preventDefault(); send.run(); }}>
      <Field label="What is it about?"><select value={draft.category} onChange={event => setDraft({ ...draft, category: event.target.value })}><option value="idea">An idea</option><option value="bug">Something is broken</option><option value="content">The lessons or answers</option><option value="other">Something else</option></select></Field>
      <Field label="How is LearnMate working for you?"><select value={draft.rating} onChange={event => setDraft({ ...draft, rating: Number(event.target.value) })}><option value={5}>Very well</option><option value={4}>Well</option><option value={3}>It is all right</option><option value={2}>Not so well</option><option value={1}>Badly</option></select></Field>
      <Field label="Your note" hint="What were you trying to do? What would make it better?"><textarea value={draft.message} onChange={event => setDraft({ ...draft, message: event.target.value })} minLength={10} maxLength={2000} required /></Field>
      <label className="check"><input type="checkbox" checked={draft.share_with_team} onChange={event => setDraft({ ...draft, share_with_team: event.target.checked })} /><span>Copy this note to the team’s planning tools<small>Your name and email are left out.</small></span></label>
      <div><button className="button" disabled={send.busy}>Send feedback</button></div>
    </form>}</Panel>
    {config?.tally_form_url && <p>Did your school give you a review form? <External href={config.tally_form_url}>Open the form</External></p>}
  </>;
}
