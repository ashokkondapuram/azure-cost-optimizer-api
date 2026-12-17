import { test, expect } from './fixtures';
import { PROD_SUB } from './constants';

// Admin users have no standalone inventory explorer (superuser only); inventory is reached through
// the findings queue (type filter) and the resource detail page.
const DISK_ID = `/subscriptions/${PROD_SUB}/resourcegroups/rg-prod-data/providers/microsoft.compute/disks/disk-orphan-backup-02`;

test('inventory type filter narrows the queue and clears again', async ({ page }) => {
  await page.goto('/action-centre');
  await page.getByRole('button', { name: 'All', exact: true }).first().click();
  const all = page.getByText(/Showing (all )?\d+ (of \d+ )?findings/);
  await expect(all).toContainText('18');
  await page.getByRole('button', { name: 'Disk', exact: true }).click();
  await expect(page.getByText('Showing 3 of 18 findings')).toBeVisible();
  await expect(page.getByRole('row', { name: /disk-orphan-data-01/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /vm-web-01/ })).toHaveCount(0);
  await page.getByRole('button', { name: 'Clear filters' }).click();
  await expect(page.getByRole('row', { name: /vm-web-01/ })).toBeVisible();
});

test('resource detail deep link shows properties from the synced inventory', async ({ page }) => {
  await page.goto(`/resource/${encodeURIComponent(DISK_ID)}`);
  await expect(page.getByText('disk-orphan-backup-02').first()).toBeVisible();
  await expect(page.getByText('1024 GB', { exact: true })).toBeVisible();
  await expect(page.getByText('Premium_LRS').first()).toBeVisible();
  await expect(page.getByText('Rule').first()).toBeVisible();
});
