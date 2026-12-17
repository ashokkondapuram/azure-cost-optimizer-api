import { test, expect } from './fixtures';

// [sidebar link label, page heading, group to expand first]
const PAGES: Array<[string, string, string?]> = [
  ['Dashboard', 'Dashboard'],
  ['Action centre', 'Action centre'],
  ['Cost explorer', 'Cost explorer'],
  ['Waste heatmap', 'Waste heatmap'],
  ['Anomaly detector', 'Anomaly detector'],
  ['Demand forecaster', 'Demand forecaster'],
  ['Cost comparison', 'Cost comparison'],
  ['Savings planner', 'Savings planner'],
  ['Reservation advisor', 'Reservation advisor'],
  ['Budget manager', 'Budget manager'],
  ['Planned maintenance', 'Planned maintenance'],
  ['Quota usage', 'Quota usage'],
  ['Sync center', 'Sync center', 'System'],
  ['Run history', 'Run history', 'System'],
  ['Activity log', 'Activity log', 'System'],
  ['Settings', 'Settings', 'System'],
  ['API explorer', 'API explorer', 'System'],
];

test('every top-level nav item loads without errors', async ({ page }) => {
  await page.goto('/dashboard');
  for (const [label, heading, group] of PAGES) {
    const link = page.getByRole('link', { name: new RegExp(`^${label}`) }).first();
    if (group) {
      const toggle = page.getByRole('button', { name: group, exact: true });
      if ((await toggle.getAttribute('aria-expanded')) === 'false') await toggle.click();
    }
    await link.click();
    await expect(page.getByRole('heading', { name: heading, exact: true }).first()).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(0);
  }
});
