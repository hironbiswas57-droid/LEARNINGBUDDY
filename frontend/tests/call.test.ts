import { expect, it, vi } from 'vitest';
import { connected } from '../src/lib/call';

vi.stubGlobal('RTCPeerConnection', class {});
it('connects every joined participant in both room formats', () => {
  const room = ['host', 'a', 'b'];
  expect(connected('a', 'host', 'multi_host', room)).toEqual(['host', 'b']);
  expect(connected('a', 'host', 'single_host', room)).toEqual(['host', 'b']);
  expect(connected('host', 'host', 'single_host', room)).toEqual(['a', 'b']);
});
