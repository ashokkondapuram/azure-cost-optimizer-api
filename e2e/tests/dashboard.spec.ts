import { test, expect } from './fixtures';
import { PROD_SUB } from './constants';

test('dashboard shows mock spend, savings and findings', async ({ page }) => {
  await page.goto('/dashboard');
  await expect(page.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeVisible();
  await expect(page.getByLabel('Active subscription')).toHaveValue(PROD_SUB);
  await expect(page.getByText(/LAST 30 DAYS SPEND/i)).toBeVisible();
  await expect(page.getByText(/USD [1-9][\d,]*\.\d\d/).first()).toBeVisible();
  await expect(page.getByText(/POTENTIAL SAVINGS/i)).toBeVisible();
  await expect(page.getByText(/\d+ open issues across \d+ resources/)).toBeVisible();
  await expect(page.getByText('Top opportunities')).toBeVisible();
});

test('dashboard "View all" opens the action centre', async ({ page }) => {
  await page.goto('/dashboard');
  await page.getByRole('link', { name: /View all/ }).click();
  await expect(page).toHaveURL(/\/action-centre/);
  await expect(page.getByRole('heading', { name: 'Action centre', level: 1 })).toBeVisible();
});
