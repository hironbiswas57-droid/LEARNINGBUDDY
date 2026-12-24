import { useEffect, useRef, useState } from 'react';
import { useData } from '../api/queries';
import { Dialog } from './Dialog';
import { Icon } from './Icon';

// One exact version. The browser refuses the file if its content ever differs.
const SCRIPT = 'https://unpkg.com/@vapi-ai/client-sdk-react@0.1.2/dist/embed/widget.umd.js';
const DIGEST = 'sha384-mnx92saNnU0GWafDj8rTa622eR8fjLlpPWkHqNvbtYuPuXLNVarSQRbCO5SvGVS5';
const TOUR = 'Welcome to LearnMate. Courses holds short lessons and your progress. Ask the study assistant when something is unclear. Labs and guides has experiments you can try at home. Study views turns your notes into mind maps, flashcards and summaries. Join a community to talk with other learners, or open a study room to work together. Send feedback whenever something could be better.';

function Assistant({ apiKey, assistant }: { apiKey: string; assistant: string }) {
  const mount = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const host = mount.current!;
    let active = true;
    const show = () => {
      if (!active) return;
      const widget = document.createElement('vapi-widget');
      Object.entries({ 'public-key': apiKey, 'assistant-id': assistant, mode: 'voice', theme: 'light', size: 'compact', 'main-label': 'LearnMate voice guide', 'start-button-text': 'Ask how to use LearnMate' }).forEach(([name, value]) => widget.setAttribute(name, value));
      host.replaceChildren(widget);
    };
    if (window.customElements.get('vapi-widget')) show();
    else {
      const script = document.querySelector<HTMLScriptElement>(`script[src="${SCRIPT}"]`) || Object.assign(document.createElement('script'), { src: SCRIPT, integrity: DIGEST, crossOrigin: 'anonymous', async: true });
      script.addEventListener('load', show);
      if (!script.isConnected) document.head.append(script);
    }
    return () => { active = false; host.replaceChildren(); };
  }, [apiKey, assistant]);
  return <><div ref={mount} /><small>When you start a call, your voice is processed by Vapi, the service behind this guide.</small></>;
}

export function VoiceGuide() {
  const [open, setOpen] = useState(false);
  const { data } = useData(open && '/integrations/public-config');
  const close = () => { window.speechSynthesis?.cancel(); setOpen(false); };
  function read() {
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(TOUR), { rate: 0.95, lang: 'en' }));
  }
  return <><button type="button" className="link" style={{ padding: '.75rem' }} onClick={() => setOpen(true)}><Icon name="sound" />Voice guide</button>
    {open && <Dialog title="Voice guide" onClose={close}>{data?.vapi_enabled ? <Assistant apiKey={data.vapi_public_key} assistant={data.vapi_assistant_id} /> : <><p>{TOUR}</p>{'speechSynthesis' in window && <button type="button" className="button" onClick={read}><Icon name="sound" />Read this aloud</button>}</>}</Dialog>}</>;
}
