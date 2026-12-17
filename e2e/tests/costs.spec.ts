import { test, expect } from './fixtures';

test('cost explorer renders KPIs and charts with mock data', async ({ page }) => {
  await page.goto('/costs');
  await expect(page.getByRole('heading', { name: 'Cost explorer', level: 1 })).toBeVisible();
  await expect(page.getByText('Avg daily spend')).toBeVisible();
  await expect(page.getByText(/USD [1-9][\d,]*\.\d\d/).first()).toBeVisible();
  await expect(page.getByText('Daily spend trend')).toBeVisible();
  await expect(page.locator('svg.ce-trend-svg')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Month-over-month' })).toBeVisible();
});

test('cost explorer service filter lists mock services', async ({ page }) => {
  await page.goto('/costs');
  const service = page.getByRole('combobox').filter({ hasText: 'All services' });
  await expect(service.getByRole('option', { name: 'Virtual Machines' })).toHaveCount(1);
  await expect(service.getByRole('option', { name: 'Azure Kubernetes Service' })).toHaveCount(1);
  await service.selectOption({ label: 'Virtual Machines' });
  await expect(page.locator('svg.ce-trend-svg')).toBeVisible();
});
