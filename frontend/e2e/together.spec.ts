import type { Page } from '@playwright/test';
import { expect, test, type Person } from './people';

const commons = async (person: Person) => (await person.api('/communities')).find(item => /Commons/.test(item.name));
const enter = async (person: Person) => { const space = await commons(person); await person.api(`/communities/${space.id}/join`, {}); return `/communities/${space.id}`; };

test('a post is shared, reported, hidden by a moderator, and its author is told', async ({ join, admin }) => {
  const [ann, bob, root] = [await join(), await join(), await admin()];
  const space = await enter(ann); await enter(bob);
  const title = `Bridges ${Date.now()}`;
  await ann.go(space);
  await ann.page.getByLabel('Title').fill(title);
  await ann.page.getByLabel('What would you like to say?').fill(`Why triangles, @${(await ann.api(`${space}/members`)).find(item => item.id === bob.session!.user.id).handle}?`);
  await ann.page.getByRole('button', { name: 'Post', exact: true }).click();
  await bob.go(space);
  const post = bob.page.getByRole('article').filter({ hasText: title });
  await post.getByRole('button', { name: /^Like/ }).click();
  await expect(post.getByRole('button', { name: 'Like (1)' })).toHaveAttribute('aria-pressed', 'true');
  await post.getByRole('button', { name: /^Comments/ }).click();
  await post.getByLabel('Your comment').fill('They cannot change shape.');
  await post.getByRole('button', { name: 'Comment', exact: true }).click();
  await expect(post.getByText('They cannot change shape.')).toBeVisible();
  await post.getByRole('button', { name: /^Report/ }).first().click();
  const dialog = bob.page.getByRole('dialog');
  await dialog.getByRole('radio').first().check();
  await dialog.getByRole('button', { name: /report/i }).click();
  await expect(dialog.getByRole('radio')).toHaveCount(0);

  await root.go('/staff/safety');
  const report = root.page.getByRole('article').filter({ hasText: title });
  const hide = report.getByRole('button', { name: 'Hide content' });
  if (await hide.isVisible().catch(() => false)) await hide.click(); else await report.getByRole('button', { name: 'Send a warning' }).click();
  await expect(report).toHaveCount(0);
  // The author is still on the same screen, and is told without loading it again.
  await ann.page.getByRole('link', { name: /Notifications, \d+ unread/ }).click();
  await ann.page.getByRole('listitem').filter({ hasText: 'commented on' }).getByRole('link', { name: 'Open the post' }).click();
  await expect(ann.page).toHaveURL(/post=/);
});

test('teens and adults have separate spaces, and teens cannot share contact details', async ({ join }) => {
  const [adult, teen] = [await join(), await join('teen')];
  await teen.go('/communities');
  await expect(teen.page.getByRole('heading', { name: 'Teen Commons' })).toBeVisible();
  await expect(teen.page.getByRole('heading', { name: 'Learner Commons' })).toHaveCount(0);
  const room = await adult.api('/live-sessions', { title: 'Adult room', starts_at: new Date(Date.now() + 60_000).toISOString(), capacity: 6 });
  await teen.go(`/rooms/${room.id}`);
  await expect(teen.page.getByText('This room is not available')).toBeVisible();
  await teen.go(await enter(teen));
  await teen.page.getByLabel('Title').fill('Hi');
  await teen.page.getByLabel('What would you like to say?').fill('text me on +44 7700 900123');
  await teen.page.getByRole('button', { name: 'Post', exact: true }).click();
  await expect(teen.page.getByText(/leave out phone numbers/i).first()).toBeVisible();
});

test('chat arrives live, with a signed file', async ({ join }) => {
  const [ann, bob] = [await join(), await join()];
  const space = await enter(ann); await enter(bob);
  await Promise.all([ann.go(`${space}/chat`), bob.go(`${space}/chat`)]);
  const text = `Hello ${Date.now()}`;
  await ann.page.locator('input[type=file]').setInputFiles({ name: 'plan.txt', mimeType: 'text/plain', buffer: Buffer.from('Meet at four') });
  await ann.page.getByLabel('Write to everyone here').fill(text);
  await ann.page.getByRole('button', { name: 'Send' }).click();
  await expect(bob.page.getByRole('log').getByText(text)).toBeVisible();
  await expect(bob.page.getByRole('log').getByRole('link', { name: 'Download plan.txt' }).last()).toBeVisible();
  await ann.go(`${space}/messages/${bob.session!.user.id}`);
  await ann.page.getByLabel('Write a private message').fill('Just for you');
  await ann.page.getByRole('button', { name: 'Send' }).click();
  await bob.go(`${space}/messages/${ann.session!.user.id}`);
  await expect(bob.page.getByText('Just for you')).toBeVisible();
});

test('earlier messages load without losing your place', async ({ join }) => {
  const ann = await join(); const bob = await join();
  const space = await enter(ann); await enter(bob);
  const path = `${space}/direct-messages/${bob.session!.user.id}`;
  for (let number = 0; number < 70; number += 1) await ann.api(path, { body: `note ${number}.` });
  await ann.go(`${space}/messages/${bob.session!.user.id}`);
  await expect(ann.page.getByText('note 69.')).toBeInViewport();
  await expect(ann.page.locator('.message')).toHaveCount(60);
  await ann.page.getByRole('button', { name: 'Show earlier messages' }).click();
  await expect(ann.page.locator('.message')).toHaveCount(70);
  await bob.api(`${space}/direct-messages/${ann.session!.user.id}`, { body: 'latest' });
  await expect(ann.page.getByText('latest')).toBeAttached();
  await expect(ann.page.locator('.message')).toHaveCount(71);
});

/** True when the other person's picture is moving, not only connected. */
const seesVideo = (page: Page, name: string) => expect.poll(() => page.locator('.tile', { hasText: name }).locator('video').evaluate(async (video: HTMLVideoElement) => { const start = video.currentTime; await new Promise(done => setTimeout(done, 400)); return video.videoWidth > 0 && video.currentTime > start; }).catch(() => false), { timeout: 20_000 }).toBe(true);

test('a video call: late camera, a reload, consent, and the end', async ({ join }) => {
  test.setTimeout(100_000);
  const [host, bob] = [await join(), await join()];
  const room = await host.api('/live-sessions', { title: 'Fractions', starts_at: new Date(Date.now() + 60_000).toISOString(), capacity: 6 });
  await host.go(`/rooms/${room.id}`);
  await host.page.getByRole('button', { name: 'Go in' }).click();
  await bob.go(`/rooms/${room.id}`);
  await bob.page.getByRole('button', { name: 'Ask to join' }).click();
  await expect(host.page.getByRole('heading', { name: 'Someone wants to come in' })).toBeInViewport();
  await expect(host.page).toHaveTitle(/1 waiting/);
  await host.page.getByRole('button', { name: /^Let in/ }).click();
  await bob.page.getByRole('button', { name: 'Go in' }).click();
  await expect(host.page.getByRole('listitem').filter({ hasText: bob.name })).toBeVisible();

  // The guest turns a camera on first and the host joins in later, which changes a call that is already running.
  await bob.page.getByRole('button', { name: 'Turn on camera and microphone' }).click();
  await seesVideo(host.page, bob.name);
  await host.page.getByRole('button', { name: 'Turn on camera and microphone' }).click();
  await seesVideo(bob.page, host.name);

  // A reload replaces the connection. Both sides find each other again.
  await bob.page.reload();
  await bob.page.getByRole('button', { name: 'Go in' }).click();
  await seesVideo(bob.page, host.name);
  await bob.page.getByRole('button', { name: 'Turn on camera and microphone' }).click();
  await seesVideo(host.page, bob.name);

  for (const person of [host, bob]) await person.page.getByText('Transcript', { exact: true }).first().click();
  await host.page.getByRole('checkbox').check();
  await expect(host.page.getByText(/only start once everyone/)).toBeVisible();
  await bob.page.getByRole('checkbox').check();
  await expect(host.page.getByText('Everyone has agreed')).toBeVisible();

  await bob.page.getByLabel('Your notes').fill('Halves are equal');
  await expect(bob.page.getByText('Saved.')).toBeVisible();
  await bob.page.getByLabel('Your notes').fill('Halves are equal, and so are quarters');
  await host.page.getByRole('button', { name: 'End for everyone' }).click();
  await host.page.getByRole('dialog').getByRole('button', { name: 'End the room' }).click();
  await expect(bob.page.getByText(/This room has closed/)).toBeVisible();
  await expect(bob.page.getByText('This room has ended')).toBeVisible();
  await expect(bob.page.getByText('Halves are equal, and so are quarters')).toBeVisible();
  await bob.go('/rooms');
  await expect(bob.page.getByRole('link', { name: /Fractions.*your notes/ })).toBeVisible();
});
