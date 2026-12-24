import { useEffect, useState } from 'react';
import { useData } from '../api/queries';
import { size } from '../lib/files';
import { Problem } from './ui';

export const Attachments = ({ items = [] }: { items?: any[] }) => items.length ? <div className="attachments">{items.map(item => <Attachment key={item.id} item={item} />)}</div> : null;

function Attachment({ item }: { item: any }) {
  const file = useData(`/community/files/${item.id}`);
  const [url, setUrl] = useState('');
  useEffect(() => {
    if (!file.data) return undefined;
    const bytes = Uint8Array.from(atob(file.data.content_base64), char => char.charCodeAt(0));
    const made = URL.createObjectURL(new Blob([bytes], { type: file.data.mime_type }));
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [file.data]);
  if (file.error) return <Problem error={file.error} retry={() => file.refetch()} />;
  if (!url) return <small>Opening {item.file_name}…</small>;
  const kind = item.mime_type.split('/')[0];
  return <figure>{kind === 'image' ? <img src={url} alt={`Shared picture: ${item.file_name}`} /> : kind === 'audio' ? <audio controls src={url} /> : kind === 'video' ? <video controls src={url} /> : null}<figcaption><a href={url} download={item.file_name}>Download {item.file_name}</a> <small>{size(item.byte_size)}</small></figcaption></figure>;
}
