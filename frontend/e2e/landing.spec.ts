import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './people';

for (const width of [1280, 375]) test(`the landing page works at ${width}px`, async ({ guest: { page } }) => {
  await page.setViewportSize({ width, height: 820 });
  await page.goto('/');
  await page.evaluate(() => document.fonts.ready);
  if (process.env.SHOTS) { await page.evaluate(() => scrollTo(0, document.body.scrollHeight)); await page.waitForTimeout(600); await page.screenshot({ path: `${process.env.SHOTS}/landing-${width}.png`, fullPage: true }); }
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(item => `${item.id}: ${item.nodes[0].target}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  for (const address of await page.locator('a[href^="/"]').evaluateAll(links => [...new Set(links.map(link => link.getAttribute('href')!))])) expect((await page.request.get(address)).status(), address).toBe(200);
  await page.getByLabel('What do you want to understand?').fill('Why does ice float?');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page).toHaveURL(/\/workspace\/tutor\?q=/);
  await page.getByRole('main').getByRole('link', { name: 'Sign in' }).click();
  await page.getByLabel('Email address').fill('root@example.test');
  await page.getByLabel('Password').fill('long enough password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('textbox', { name: 'Your question' })).toHaveValue('Why does ice float?');
});
