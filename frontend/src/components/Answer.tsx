import { Fragment, type ReactNode } from 'react';
import { External } from './ui';

type Link = { ref: string; url: string; label: string };
type PrivateSource = { ref: string; title: string; chunk_index: number };

/** Shows an answer written in simple Markdown. Everything becomes React elements, so text can never turn into markup. */
export function Answer({ content, links = [], own = [] }: { content: string; links?: Link[]; own?: PrivateSource[] }) {
  const inline = (text: string): ReactNode => text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[RP]\d+\])/g).map((part, index) => {
    const ref = /^\[([RP]\d+)\]$/.exec(part)?.[1];
    const link = ref && links.find(item => item.ref === ref);
    const mine = ref && own.find(item => item.ref === ref);
    if (link) return <External key={index} className="cite" href={link.url} aria-label={`Source: ${link.label}`}>{ref}</External>;
    if (mine) return <span key={index} className="cite" title={`${mine.title}, excerpt ${mine.chunk_index + 1}`}>{ref}</span>;
    if (/^\*\*.+\*\*$/.test(part)) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (/^`.+`$/.test(part)) return <code key={index}>{part.slice(1, -1)}</code>;
    return <Fragment key={index}>{part}</Fragment>;
  });
  const blocks: { kind: 'h' | 'p' | 'ul' | 'ol'; lines: string[] }[] = [];
  let open = false;
  for (const line of String(content || '').split('\n')) {
    const heading = /^#{1,4}\s+(.+)/.exec(line);
    const item = /^\s*([-*]|\d+[.)])\s+(.+)/.exec(line);
    if (heading) { blocks.push({ kind: 'h', lines: [heading[1]] }); open = false; }
    else if (item) {
      const kind = /\d/.test(item[1]) ? 'ol' : 'ul';
      if (open && blocks.at(-1)!.kind === kind) blocks.at(-1)!.lines.push(item[2]);
      else blocks.push({ kind, lines: [item[2]] });
      open = true;
    } else {
      if (line.trim()) { blocks.push({ kind: 'p', lines: [line.trim()] }); open = false; }
    }
  }
  return <div className="answer prose">{blocks.map(({ kind, lines }, index) => {
    if (kind === 'h') return <h4 key={index}>{inline(lines[0])}</h4>;
    if (kind === 'p') return <p key={index}>{inline(lines[0])}</p>;
    const List = kind;
    return <List key={index}>{lines.map((line, at) => <li key={at}>{inline(line)}</li>)}</List>;
  })}</div>;
}

export function ReadingLinks({ links = [] }: { links?: Link[] }) {
  if (!links.length) return null;
  return <div className="reading"><h4>Read more</h4><ul>{links.map(link => <li key={link.ref}><External href={link.url}>{link.label}</External></li>)}</ul></div>;
}
