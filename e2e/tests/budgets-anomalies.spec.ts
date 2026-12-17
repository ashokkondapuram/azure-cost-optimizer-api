import { test, expect } from './fixtures';

test('budget manager loads with summary tiles and empty state', async ({ page }) => {
  await page.goto('/budgets');
  await expect(page.getByRole('heading', { name: 'Budget manager', level: 1 })).toBeVisible();
  await expect(page.getByText('TOTAL BUDGETED')).toBeVisible();
  await expect(page.getByRole('button', { name: 'New budget' }).first()).toBeVisible();
});

test('anomaly detector charts the mock daily cost series', async ({ page }) => {
  await page.goto('/anomaly-detector');
  await expect(page.getByRole('heading', { name: 'Anomaly detector', level: 1 })).toBeVisible();
  await expect(page.getByText('Daily cost — 30d baseline')).toBeVisible();
  await expect(page.locator('.recharts-surface').first()).toBeVisible();
  await expect(page.getByText('Anomaly alerts')).toBeVisible();
});
