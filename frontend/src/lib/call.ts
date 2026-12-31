/**
 * Video calls between browsers, using the "perfect negotiation" pattern: either side may start or change the call at any
 * time, and when both do so at once the polite side gives way.
 *
 * Every connection has a random `link` id that travels with its messages. A reload or a rejoin creates a new link, so a
 * message meant for an earlier connection is recognised and ignored, and the other side starts afresh.
 */
export type Signal = { sender_id: string; signal_type: 'offer' | 'answer' | 'ice'; payload: any };
type Peer = { channel: RTCDataChannel; pc: RTCPeerConnection; link: string; remote: string; stream: MediaStream; making: boolean; ignoring: boolean; early: RTCIceCandidateInit[]; timer?: ReturnType<typeof setTimeout> };
type Options = {
  me: string; iceServers: RTCIceServer[];
  send: (to: string, type: Signal['signal_type'], payload: any) => Promise<unknown>;
  onChange: (streams: Record<string, MediaStream>, states: Record<string, RTCPeerConnectionState>) => void;
  onRoomData?: (from: string, data: any) => void;
  create?: (config: RTCConfiguration) => RTCPeerConnection;
};
const RECOVER_AFTER = 4000;

export class Call {
  private peers = new Map<string, Peer>();
  private tracks: MediaStreamTrack[] = [];
  private local: MediaStream | null = null;
  private closed = false;
  constructor(private options: Options) {}

  /** Connects to the people in the room and lets go of those who left. */
  follow(people: string[]) {
    if (this.closed) return;
    for (const id of this.peers.keys()) if (!people.includes(id)) this.drop(id);
    for (const id of people) if (!this.peers.has(id)) { this.open(id); this.greet(id); }
  }

  /** Shares a camera or microphone. This can happen long after joining. */
  share(stream: MediaStream) {
    this.local = stream;
    this.tracks = stream.getTracks();
    this.peers.forEach(peer => this.addTracks(peer));
  }

  /** Swaps the picture, for example for a shared screen, without starting the call again. */
  async showVideo(track: MediaStreamTrack | null) {
    this.tracks = [...this.tracks.filter(item => item.kind !== 'video'), ...(track ? [track] : [])];
    for (const peer of this.peers.values()) {
      const sender = peer.pc.getTransceivers().find(item => item.sender.track?.kind === 'video' || (item.sender.track === null && item.receiver.track.kind === 'video' && item.direction.startsWith('send')))?.sender;
      if (sender) await sender.replaceTrack(track);
      else this.addTracks(peer);
    }
  }

  /** Send a small room tool message to connected peers. */
  sendRoomData(data: unknown) {
    const message = JSON.stringify(data);
    for (const peer of this.peers.values()) {
      if (peer.channel.readyState === 'open') {
        try { peer.channel.send(message); } catch { /* The peer may have just left. */ }
      }
    }
  }

  close() {
    this.closed = true;
    [...this.peers.keys()].forEach(id => this.drop(id));
  }

  async receive({ sender_id: from, signal_type: type, payload }: Signal) {
    if (this.closed) return;
    let peer = this.peers.get(from) || this.open(from);
    if (payload.to && payload.to !== peer.link) return; // Meant for a connection that no longer exists here.
    if (payload.from && payload.from !== peer.remote) {
      // The other side started again. A used connection cannot be reused; an unused one only needs to repeat its offer.
      if (peer.pc.remoteDescription) { this.drop(from); peer = this.open(from); }
      peer.remote = payload.from;
      if (peer.pc.signalingState === 'have-local-offer' && type !== 'offer') await this.say(from, peer, 'offer', this.describe(peer));
    }
    const { pc } = peer;
    if (type === 'ice') {
      if (!payload.candidate) return; // Only a greeting.
      if (!pc.remoteDescription) { peer.early.push(payload.candidate); return; }
      try { await pc.addIceCandidate(payload.candidate); }
      catch (error) { if (!peer.ignoring) throw error; }
      return;
    }
    const collision = type === 'offer' && (peer.making || pc.signalingState !== 'stable');
    const polite = this.options.me > from;
    peer.ignoring = collision && !polite;
    if (peer.ignoring || (type === 'answer' && pc.signalingState !== 'have-local-offer')) return;
    await pc.setRemoteDescription({ type, sdp: payload.sdp });
    for (const candidate of peer.early.splice(0)) await pc.addIceCandidate(candidate).catch(() => {});
    if (type === 'offer') {
      await pc.setLocalDescription();
      await this.say(from, peer, 'answer', this.describe(peer));
    }
  }

  private open(id: string): Peer {
    const pc = (this.options.create || (config => new RTCPeerConnection(config)))({ iceServers: this.options.iceServers });
    const channel = pc.createDataChannel('room-tools', { negotiated: true, id: 0 });
    channel.onopen = () => { channel.send(JSON.stringify({ type: 'board-request' })); };
    channel.onmessage = event => {
      try { this.options.onRoomData?.(id, JSON.parse(event.data)); } catch { /* Ignore incomplete messages. */ }
    };
    const peer: Peer = { channel, pc, link: crypto.randomUUID(), remote: '', stream: new MediaStream(), making: false, ignoring: false, early: [] };
    this.peers.set(id, peer);
    const current = () => this.peers.get(id) === peer && !this.closed;
    pc.onnegotiationneeded = async () => {
      try {
        peer.making = true;
        await pc.setLocalDescription();
        if (current()) await this.say(id, peer, 'offer', this.describe(peer));
      } catch { /* The connection closed, or the message was lost. Recovery below tries again. */ }
      finally { peer.making = false; }
    };
    pc.onicecandidate = ({ candidate }) => { if (candidate && current()) this.say(id, peer, 'ice', { candidate: candidate.toJSON() }).catch(() => {}); };
    pc.ontrack = ({ track }) => {
      peer.stream.getTracks().filter(item => item.kind === track.kind).forEach(item => peer.stream.removeTrack(item));
      peer.stream.addTrack(track);
      track.onunmute = track.onmute = () => this.report();
      this.report();
    };
    pc.onconnectionstatechange = () => {
      clearTimeout(peer.timer);
      if (!current()) return;
      if (pc.connectionState === 'failed') pc.restartIce();
      // A short drop often repairs itself, so wait a moment before restarting.
      else if (pc.connectionState === 'disconnected') peer.timer = setTimeout(() => { if (current() && pc.connectionState !== 'connected') pc.restartIce(); }, RECOVER_AFTER);
      this.report();
    };
    this.addTracks(peer);
    return peer;
  }

  private addTracks(peer: Peer) {
    for (const track of this.tracks) if (!peer.pc.getSenders().some(sender => sender.track?.kind === track.kind)) peer.pc.addTrack(track, this.local!);
  }

  private describe = ({ pc }: Peer) => ({ type: pc.localDescription!.type, sdp: pc.localDescription!.sdp });
  private say = (id: string, peer: Peer, type: Signal['signal_type'], payload: any) => this.options.send(id, type, { ...payload, from: peer.link, ...(peer.remote ? { to: peer.remote } : {}) });
  private greet(id: string) { this.say(id, this.peers.get(id)!, 'ice', {}).catch(() => {}); }

  private drop(id: string) {
    const peer = this.peers.get(id);
    if (!peer) return;
    clearTimeout(peer.timer);
    this.peers.delete(id);
    peer.pc.close();
    this.report();
  }

  private report() {
    const entries = [...this.peers];
    this.options.onChange(Object.fromEntries(entries.filter(([, peer]) => peer.stream.getTracks().length).map(([id, peer]) => [id, peer.stream])), Object.fromEntries(entries.map(([id, peer]) => [id, peer.pc.connectionState])));
  }
}

/** Every joined person can hear and see the other people in the room. */
export const connected = (me: string, _host: string, _mode: string, joined: string[]) => joined.filter(id => id !== me);


