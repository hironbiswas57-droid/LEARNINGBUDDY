import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './people';

const OPEN = ['/', '/courses', '/answers', '/curiosity', '/curiosity/ask', '/curiosity/circles', '/focus', '/labs', '/labs/guides', '/labs/library', '/labs/brainstorm', '/study-views', '/journeys', '/feedback', '/sign-in', '/sign-up', '/forgot-password', '/nothing-here'];
const MINE = ['/', '/tutor', '/quizzes', '/notes', '/career', '/communities', '/rooms', '/goals', '/account', '/notifications', '/curiosity'];
const STAFF = ['/staff/safety', '/staff/feedback', '/staff/ai-review', '/staff/service'];
const shots = process.env.SHOTS;

/** Every screen, on a desktop and a phone: accessible, with a heading and a title, and no sideways scrolling. */
for (const [size, viewport] of [['desktop', { width: 1280, height: 860 }], ['phone', { width: 375, height: 780 }]] as const) {
  for (const [who, paths] of [['guest', OPEN], ['learner', MINE], ['staff', STAFF]] as const) {
    test(`${who} screens on a ${size}`, async ({ guest, join, admin }) => {
      test.setTimeout(120_000);
      const person = who === 'guest' ? guest : who === 'staff' ? await admin() : await join();
      const { page } = person;
      await page.setViewportSize(viewport);
      const found: string[] = [];
      for (const path of paths) {
        await person.go(path);
        await expect(page.locator('h1').first()).toBeVisible();
        await expect(page.locator('.loading')).toHaveCount(0);
        await page.evaluate(() => document.fonts.ready);
        if (shots) await page.screenshot({ path: `${shots}/${size}-${who}${path.replaceAll('/', '_')}.png`, fullPage: true });
        const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
        found.push(...violations.map(item => `${path} ${item.id}: ${item.nodes.slice(0, 3).map(node => `${node.target} ${node.any[0]?.message || ''}`).join(' | ')}`));
        if (await page.locator('h1').count() !== 1) found.push(`${path} needs exactly one main heading`);
        const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        if (await page.locator('.problem').count()) found.push(`${path} shows a problem: ${await page.locator('.problem').first().innerText()}`);
        if (extra > 0) found.push(`${path} is ${extra}px too wide`);
        if (path !== '/' && await page.title() === 'LearnMate') found.push(`${path} has no title of its own`);
      }
      expect(found).toEqual([]);
    });
  }
}

const LONG = 'https://example.test/' + 'averyveryverylongaddresswithoutspaces'.repeat(4);

test('long links and very large text fit on a small phone', async ({ join }) => {
  test.setTimeout(120_000);
  const person = await join('teen');
  const { page, go } = person;
  const group = (await person.api('/communities'))[0];
  await person.api(`/communities/${group.id}/join`, {});
  await person.api(`/communities/${group.id}/discussions`, { title: LONG.slice(0, 170), body: LONG });
  await person.api('/goals', { title: LONG.slice(0, 130) });
  await person.api('/learning/artifacts', { artifact_type: 'summary', title: LONG.slice(0, 170), content: { summary: LONG }, source_kind: 'learner_notes' });
  const found: string[] = [];
  // 180 pixels is a 360 pixel phone with text at twice its size.
  for (const width of [360, 180]) {
    await page.setViewportSize({ width, height: width * 2 });
    for (const path of ['/', '/goals', '/study-views', '/tutor', '/courses', `/communities/${group.id}`, `/communities/${group.id}/chat`, '/rooms']) {
      await go(path);
      await expect(page.locator('h1').first()).toBeVisible();
      await expect(page.locator('.loading')).toHaveCount(0);
      if (shots) await page.screenshot({ path: `${shots}/w${width}${path.replace(group.id, 'group').replaceAll('/', '_')}.png` });
      const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      if (extra > 0) found.push(`${path} at ${width} is ${extra}px too wide`);
    }
  }
  await page.setViewportSize({ width: 360, height: 640 });
  for (const path of ['/docs', '/research', '/']) {
    await page.goto(path);
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (extra > 0) found.push(`site ${path} is ${extra}px too wide`);
  }
  expect(found).toEqual([]);
});
