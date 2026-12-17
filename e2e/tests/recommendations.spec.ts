import { test, expect } from './fixtures';

const row = (page, name: string) => page.getByRole('row', { name: new RegExp(name) });

test.beforeEach(async ({ page }) => {
  await page.goto('/action-centre');
  // Default view hides some findings; "All" shows the whole queue.
  await page.getByRole('button', { name: 'All', exact: true }).first().click();
});

test('unattached disks are listed with savings amounts', async ({ page }) => {
  await page.getByRole('button', { name: 'Disk', exact: true }).click();
  await expect(row(page, 'disk-orphan-backup-02')).toContainText('$66');
  await expect(row(page, 'disk-orphan-data-01')).toContainText('$33');
  await expect(row(page, 'disk-orphan-old-03')).toContainText('$8');
  await expect(page.getByText('Showing 3 of')).toBeVisible();
});

test('orphaned public IP is listed under Network', async ({ page }) => {
  await page.getByRole('button', { name: 'Network', exact: true }).click();
  await expect(row(page, 'pip-orphan-01')).toContainText('Delete idle static public IPs');
});

test('idle VMs are listed under VM', async ({ page }) => {
  await page.getByRole('button', { name: 'VM', exact: true }).click();
  await expect(row(page, 'vm-legacy-idle')).toBeVisible();
  await expect(row(page, 'vm-batch-idle')).toBeVisible();
});

test('opening a finding shows its evidence drawer', async ({ page }) => {
  await page.getByRole('button', { name: 'Disk', exact: true }).click();
  await row(page, 'disk-orphan-backup-02').click();
  await expect(page.getByText('DISK_UNUSED_EXTENDED', { exact: true })).toBeVisible();
  await expect(page.getByText('$66/mo')).toBeVisible();
  await expect(page.getByText('Unattached').first()).toBeVisible();
});
