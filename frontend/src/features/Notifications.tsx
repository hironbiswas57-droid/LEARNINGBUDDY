import { getPage, post } from '../api/client';
import { useAction, useRefresh } from '../api/queries';
import { useInfiniteQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useSession } from '../app/session';
import { Cover, Empty, Loaded, More, Panel, SignInFirst } from '../components/ui';
import { when } from '../lib/format';

const ACTIONS: Record<string, string> = { community_comment: 'Open the post', community_mention: 'See where', community_dm: 'Read and reply' };
/** Only addresses inside the workspace. Older notifications have none. */
const place = (item: any) => /^\/[a-z]/.test(item.link || '') ? item.link : ACTIONS[item.kind] ? '/communities' : '';

export default function Notifications() {
  const { user } = useSession();
  return <><Cover title="Notifications">Replies, mentions and messages from the last while.</Cover>{user ? <Inbox /> : <SignInFirst title="Sign in to see your notifications">They tell you when someone replies or mentions you.</SignInFirst>}</>;
}

function Inbox() {
  const refresh = useRefresh();
  const list = useInfiniteQuery({ queryKey: ['/notifications', 'pages'], initialPageParam: '', queryFn: ({ pageParam, signal }) => getPage('/notifications', pageParam, 0, signal) as Promise<any>, getNextPageParam: page => page.next });
  const items = list.data?.pages.flatMap(page => page.items.notifications) || [];
  const readAll = useAction(() => post('/notifications/read-all'), { onDone: () => refresh('/notifications') });
  const read = (item: any) => { if (!item.read_at) post(`/notifications/${item.id}/read`).then(() => refresh('/notifications'), () => {}); };
  return <Panel action={items.some(item => !item.read_at) && <button type="button" className="button quiet small" disabled={readAll.busy} onClick={() => readAll.run()}>Mark all as read</button>}>
    <Loaded<any[]> from={{ ...list, items }} empty={<Empty title="Nothing new">You will hear from us here when someone replies to you.</Empty>}>{rows => <ul className="rows">{rows.map(item => <li className="item" key={item.id}><div><strong>{item.title}</strong><p>{item.body}</p><small>{when(item.created_at)}</small></div>{!item.read_at && <span className="tag warn">New</span>}{place(item) && <Link to={place(item)} onClick={() => read(item)}>{item.link ? ACTIONS[item.kind] || 'Open' : 'Open communities'}</Link>}</li>)}</ul>}</Loaded>
    <More list={{ more: list.hasNextPage ? () => list.fetchNextPage() : null, isFetchingNextPage: list.isFetchingNextPage }}>Show older</More>
  </Panel>;
}
