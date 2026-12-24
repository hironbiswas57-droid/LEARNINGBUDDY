import { useState } from 'react';
import { Link, NavLink, useNavigate, useParams } from 'react-router';
import { patch, post } from '../api/client';
import { useAction, useAll, useData, usePages } from '../api/queries';
import { useSession, useUser } from '../app/session';
import { Attachments } from '../components/Attachments';
import { Chat } from '../components/Chat';
import { Dialog } from '../components/Dialog';
import { BlockButton, ReportButton } from '../components/safety';
import { Cover, Empty, Field, Loaded, More, Panel, SignInFirst } from '../components/ui';
import { count, initials, when } from '../lib/format';
import { ACCEPT, uploadFiles } from '../lib/community-files';

type Community = { id: string; name: string; subject: string; kind: string; description: string; member_count: number; is_member: number };

export default function Communities() {
  const { user } = useSession();
  const list = useData<Community[]>('/communities');
  const go = useNavigate();
  const join = useAction((item: Community) => post(`/communities/${item.id}/join`), { refresh: ['/communities'], onDone: (_, item) => go(`/communities/${item.id}`) });
  return <><Cover title="Communities">Ask, share what you are learning, and find people studying the same thing.</Cover>
    {!user && <SignInFirst title="Join in">You can see which groups exist. You need an account to read and post, because teens and adults have separate spaces.</SignInFirst>}
    <Panel><Loaded<Community[]> from={list} empty={<Empty title="No communities for your age group yet">Study circles in Curiosity are a good place to start.</Empty>}>{items => <ul className="rows">{items.map(item => <li className="item" key={item.id}><div className="stack tight"><h2>{item.name}</h2><p>{item.description || 'Share questions, ideas and useful resources.'}</p><p className="muted">{item.subject}, {count(item.member_count, 'member')}</p></div>{user && (item.is_member ? <Link className="button" to={`/communities/${item.id}`}>Open<span className="hidden-text"> {item.name}</span></Link> : <button type="button" className="button quiet" disabled={join.busy} onClick={() => join.run(item)}>Join<span className="hidden-text"> {item.name}</span></button>)}</li>)}</ul>}</Loaded></Panel>
  </>;
}

/** One community: its posts, its live chat, or a private conversation with one member. */
export function CommunityPage() {
  const { user } = useSession();
  return user ? <Space /> : <><Cover title="Community" /><SignInFirst title="Sign in to open this community">You will come straight back here.</SignInFirst></>;
}

function Space() {
  const { id = '', tab = 'posts', peer = '' } = useParams();
  const user = useUser();
  const all = useData<Community[]>('/communities');
  const space = all.data?.find(item => item.id === id);
  const base = `/communities/${id}` as const;
  const members = useAll(!!space?.is_member && `${base}/members`);
  const [person, setPerson] = useState('');
  const join = useAction(() => post(`${base}/join`), { refresh: ['/communities'] });
  const people = members.data || [];
  const other = people.find(item => item.id === peer);
  if (all.data && !space) return <><Cover title="Community" /><Panel><Empty title="We could not find that community" action={<Link to="/communities">See all communities</Link>} /></Panel></>;
  return <><Cover title={space?.name || 'Community'}>{space?.description}</Cover><div><Link to="/communities">All communities</Link></div>
    <Loaded<Community[]> from={all}>{() => !space!.is_member ? <Panel><Empty title="You have not joined yet" action={<button type="button" className="button" disabled={join.busy} onClick={() => join.run()}>Join {space!.name}</button>}>Members can post, chat and message each other.</Empty></Panel> : <div className="split">
      <div className="stack">
        <nav className="tabs" aria-label="Community sections"><NavLink to={base} end>Posts</NavLink><NavLink to={`${base}/chat`}>Live chat</NavLink>{tab === 'messages' && <NavLink to={`${base}/messages/${peer}`}>{other?.display_name || 'Private messages'}</NavLink>}</nav>
        {tab === 'chat' ? <GroupChat base={base} id={id} people={people} onPerson={setPerson} />
          : tab === 'messages' ? <Chat key={peer} label={`Private messages with ${other?.display_name || 'a member'}`} path={`${base}/direct-messages/${peer}`} topic={`messages:${id}:${peer}`} type="direct_message" maxLength={4000} placeholder="Write a private message" renderBody={message => <><p>{message.body}</p><Attachments items={message.attachments} /></>} />
            : <Posts base={base} id={id} people={people} onPerson={setPerson} />}
      </div>
      <Panel title="Members" note={count(people.length, 'person', 'people')}><ul className="members">{people.map(item => <li key={item.id}><button type="button" className="row-button person" onClick={() => setPerson(item.id)}><span className="avatar" aria-hidden="true">{initials(item.display_name)}</span><span><strong>{item.display_name}{item.id === user.id && ' (you)'}</strong><small>@{item.handle}</small></span></button></li>)}</ul></Panel>
    </div>}</Loaded>
    {person && <Profile id={person} base={base} member={people.find(item => item.id === person)} onClose={() => setPerson('')} />}
  </>;
}

function Profile({ id, base, member, onClose }: { id: string; base: `/communities/${string}`; member?: any; onClose: () => void }) {
  const user = useUser();
  const profile = useData(`/community/profiles/${id}`);
  const go = useNavigate();
  const follow = useAction(() => post(`${base}/members/${id}/follow`, { follow: !member.is_following }), { refresh: [`${base}/members`] });
  return <Dialog title={profile.data?.display_name || 'Profile'} area="area-together" onClose={onClose}><Loaded<any> from={profile}>{value => <div className="stack"><p className="muted">@{value.handle}{member && `, ${count(member.follower_count || 0, 'follower')}`}</p><p>{value.bio || 'No introduction yet.'}</p>
    {id === user.id ? <Link className="button" to="/account">Edit my introduction</Link> : <div className="row">{member && <><button type="button" className="button" onClick={() => { onClose(); go(`${base}/messages/${id}`); }}>Message</button><button type="button" className="button quiet" aria-pressed={!!member.is_following} disabled={follow.busy} onClick={() => follow.run()}>{member.is_following ? 'Following' : 'Follow'}</button></>}<BlockButton person={{ id, name: value.display_name }} onDone={() => { onClose(); go(base); }} /><ReportButton type="profile" id={id} owner={{ id, name: value.display_name }} /></div>}
  </div>}</Loaded></Dialog>;
}

/** Turns @handles of members into buttons. */
function Mentions({ text, people, onPerson }: { text: string; people: any[]; onPerson: (id: string) => void }) {
  return <p className="written">{String(text || '').split(/(@[a-z0-9][a-z0-9-]{1,31})/gi).map((part, index) => {
    const person = part[0] === '@' && people.find(item => item.handle?.toLowerCase() === part.slice(1).toLowerCase());
    return person ? <button type="button" className="link" key={index} onClick={() => onPerson(person.id)}>{part}</button> : part;
  })}</p>;
}

function Files({ files, onChange }: { files: File[]; onChange: (files: File[]) => void }) {
  return <div className="row"><label className="button quiet small upload">Add files<input type="file" multiple accept={ACCEPT} onChange={event => { onChange([...(event.target.files || [])].slice(0, 5)); event.target.value = ''; }} /></label>{files.length > 0 && <><small>{files.map(file => file.name).join(', ')}</small><button type="button" className="link" onClick={() => onChange([])}>Remove</button></>}</div>;
}

type Inside = { base: `/communities/${string}`; id: string; people: any[]; onPerson: (id: string) => void };
function GroupChat({ base, id, people, onPerson }: Inside) {
  const user = useUser();
  const [files, setFiles] = useState<File[]>([]);
  return <Chat key={id} label="Group chat" path={`${base}/chat`} topic={`chat:${id}`} type="chat" maxLength={4000} placeholder="Write to everyone here" onPerson={onPerson} canSendEmpty={files.length > 0}
    attach={() => uploadFiles(files, id, user.id)} onSent={() => setFiles([])} tools={<Files files={files} onChange={setFiles} />}
    renderBody={message => <><Mentions text={message.body} people={people} onPerson={onPerson} /><Attachments items={message.attachments} /></>} />;
}

function Posts({ base, id, people, onPerson }: Inside) {
  const user = useUser();
  const [draft, setDraft] = useState({ title: '', body: '' });
  const [files, setFiles] = useState<File[]>([]);
  const posts = usePages(`${base}/discussions`);
  const add = useAction(async () => post(`${base}/discussions`, { ...draft, attachments: await uploadFiles(files, id, user.id) }), { done: 'Posted.', refresh: [`${base}/discussions`], onDone: () => { setDraft({ title: '', body: '' }); setFiles([]); } });
  return <>
    <Panel title="Start a conversation"><form className="form" onSubmit={event => { event.preventDefault(); add.run(); }}><Field label="Title"><input value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })} maxLength={180} required /></Field><Field label="What would you like to say?" hint="Type @ and someone’s handle to mention them."><textarea value={draft.body} onChange={event => setDraft({ ...draft, body: event.target.value })} maxLength={5000} /></Field><Files files={files} onChange={setFiles} /><div><button className="button" disabled={add.busy}>{add.busy ? 'Posting…' : 'Post'}</button></div></form></Panel>
    <Panel title="Posts"><Loaded<any[]> from={posts} empty={<Empty title="Nothing posted yet">Ask the first question. Someone else is probably wondering too.</Empty>}>{items => <div className="rows">{items.map(item => <Post key={item.feed_key || item.id} item={item} base={base} people={people} onPerson={onPerson} />)}</div>}</Loaded><More list={posts}>Show older posts</More></Panel>
  </>;
}

function Post({ item, base, people, onPerson }: { item: any } & Omit<Inside, 'id'>) {
  const user = useUser();
  const [editing, setEditing] = useState<{ title: string; body: string } | null>(null);
  const [open, setOpen] = useState(false);
  const changed = { refresh: [`${base}/discussions`] };
  const like = useAction(() => post(`/community/posts/${item.id}/likes`, { liked: !item.is_liked }), changed);
  const repost = useAction(() => post(`/community/posts/${item.id}/reposts`), { ...changed, done: 'Shared again with this community.' });
  const save = useAction(() => patch(`${base}/discussions/${item.id}`, editing!), { ...changed, done: 'Post updated.', onDone: () => setEditing(null) });
  return <article className="post stack tight">
    {item.reposted_by_name && <small>Shared again by {item.reposted_by_name}</small>}
    <header className="row"><span className="avatar" aria-hidden="true">{initials(item.display_name)}</span><button type="button" className="link" onClick={() => onPerson(item.user_id)}>{item.display_name}</button><small>{when(item.created_at)}{item.updated_at && ', edited'}</small></header>
    {editing ? <form className="form" onSubmit={event => { event.preventDefault(); save.run(); }}><Field label="Title"><input value={editing.title} onChange={event => setEditing({ ...editing, title: event.target.value })} maxLength={180} required /></Field><Field label="Text"><textarea value={editing.body} onChange={event => setEditing({ ...editing, body: event.target.value })} maxLength={5000} /></Field><div className="row"><button className="button" disabled={save.busy}>Save</button><button type="button" className="button quiet" onClick={() => setEditing(null)}>Cancel</button></div></form>
      : <><h3>{item.title}</h3>{item.body && <Mentions text={item.body} people={people} onPerson={onPerson} />}<Attachments items={item.attachments} /></>}
    <div className="row"><button type="button" className="button quiet small" aria-pressed={!!item.is_liked} disabled={like.busy} onClick={() => like.run()}>Like ({item.like_count || 0})</button><button type="button" className="button quiet small" aria-expanded={open} onClick={() => setOpen(!open)}>Comments ({item.reply_count || 0})</button><button type="button" className="button quiet small" disabled={!!item.is_reposted || repost.busy} onClick={() => repost.run()}>{item.is_reposted ? 'Shared' : 'Share again'} ({item.repost_count || 0})</button>{item.user_id === user.id ? !editing && <button type="button" className="link" onClick={() => setEditing({ title: item.title, body: item.body })}>Edit</button> : <ReportButton type="post" id={item.id} owner={{ id: item.user_id, name: item.display_name }} />}</div>
    {open && <Comments id={item.id} changed={[`${base}/discussions`]} onPerson={onPerson} />}
  </article>;
}

function Comments({ id, changed, onPerson }: { id: string; changed: string[]; onPerson: (id: string) => void }) {
  const path = `/community/posts/${id}/comments` as const;
  const list = usePages(path);
  const [text, setText] = useState('');
  const add = useAction(() => post(path, { body: text.trim() }), { refresh: [path, ...changed], onDone: () => setText('') });
  return <section className="comments" aria-label="Comments"><Loaded<any[]> from={list} empty={<p className="muted">No comments yet.</p>}>{items => <div className="rows">{items.map(item => <article key={item.id}><header className="row"><button type="button" className="link" onClick={() => onPerson(item.user_id)}>{item.display_name}</button><small>{when(item.created_at)}</small></header><p className="written">{item.body}</p><ReportButton type="comment" id={item.id} owner={{ id: item.user_id, name: item.display_name }} /></article>)}</div>}</Loaded><More list={list}>Show later comments</More>
    <form className="compose" onSubmit={event => { event.preventDefault(); if (text.trim()) add.run(); }}><label><span className="hidden-text">Your comment</span><input value={text} onChange={event => setText(event.target.value)} maxLength={2000} placeholder="Add a comment" /></label><button className="button" disabled={add.busy || !text.trim()}>Comment</button></form></section>;
}
