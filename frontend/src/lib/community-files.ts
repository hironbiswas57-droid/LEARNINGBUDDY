import { post, sendFile } from '../api/client';

const TYPES: Record<string, string> = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp', pdf: 'application/pdf', txt: 'text/plain', mp3: 'audio/mpeg', ogg: 'audio/ogg', wav: 'audio/wav', m4a: 'audio/mp4', mp4: 'video/mp4', webm: 'video/webm' };
export const ACCEPT = Object.keys(TYPES).map(type => `.${type}`).join(',');
const LIMIT = 6_000_000;
type Device = { deviceId: string; publicKey: JsonWebKey; privateKey: CryptoKey };

const base64 = (buffer: ArrayBuffer) => btoa(String.fromCharCode(...new Uint8Array(buffer)));
const hex = (buffer: ArrayBuffer) => [...new Uint8Array(buffer)].map(byte => byte.toString(16).padStart(2, '0')).join('');
const settled = <T>(request: IDBRequest<T>) => new Promise<T>((resolve, reject) => { request.onsuccess = () => resolve(request.result); request.onerror = () => reject(request.error); });

/** This browser's signing key. The private half never leaves it and cannot be read back. */
async function thisDevice(userId: string): Promise<Device> {
  if (!window.crypto?.subtle || !window.indexedDB) throw new Error('This browser cannot sign files. Use an up-to-date browser over HTTPS.');
  const opening = indexedDB.open('learnmate-community-devices', 1);
  opening.onupgradeneeded = () => opening.result.createObjectStore('keys');
  const database = await settled(opening);
  let device: Device | undefined = await settled(database.transaction('keys').objectStore('keys').get(userId));
  if (!device) {
    const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
    const privateKey = await crypto.subtle.importKey('pkcs8', await crypto.subtle.exportKey('pkcs8', pair.privateKey), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
    device = { deviceId: crypto.randomUUID(), publicKey: await crypto.subtle.exportKey('jwk', pair.publicKey), privateKey };
    await settled(database.transaction('keys', 'readwrite').objectStore('keys').put(device, userId));
  }
  database.close();
  await post('/community/devices', { device_id: device.deviceId, public_key: device.publicKey as any });
  return device;
}

/** Signs and uploads files, and returns their ids. */
export async function uploadFiles(files: File[], communityId: string, userId: string): Promise<string[]> {
  if (!files.length) return [];
  for (const file of files) if (file.size > LIMIT) throw new Error(`${file.name} is larger than 6 MB.`);
  const device = await thisDevice(userId);
  const ids: string[] = [];
  for (const file of files) {
    const mime = file.type || TYPES[file.name.split('.').pop()!.toLowerCase()];
    if (!mime) throw new Error(`${file.name} is a type of file that cannot be shared here.`);
    const sha256 = hex(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
    const name = file.name.split(/[\\/]/).pop()!.trim().slice(0, 120);
    const details = { community_id: communityId, device_id: device.deviceId, file_name: name, mime_type: mime, sha256 };
    // The server checks this exact text, so the order of the fields matters.
    const signature = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, device.privateKey, new TextEncoder().encode(JSON.stringify({ ...details, size: file.size })));
    ids.push((await sendFile('/community/files', file, { ...details, signature: base64(signature) })).id);
  }
  return ids;
}
