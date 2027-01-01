import { expect, test } from '@playwright/test';

test('guest can recover from an empty answer search', async ({ page }) => {
  await page.goto('/workspace/answers');
  await expect(page.getByRole('link', { name: /NASA Space Place/ }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Photosynthesis' }).click();
  await expect(page.getByRole('searchbox')).toHaveValue('Photosynthesis');
  await page.getByRole('button', { name: 'Clear filters' }).first().click();
  await expect(page.getByRole('searchbox')).toHaveValue('');
  await page.getByRole('searchbox').fill('zzzz no matching lesson');
  await expect(page.getByRole('heading', { name: 'No answers match' })).toBeVisible();
  await page.getByRole('link', { name: 'Ask study assistant' }).click();
  await expect(page).toHaveURL(/\/workspace\/tutor\?q=/);
});
