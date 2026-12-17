import { test as unguarded } from '@playwright/test';
import { test, expect } from './fixtures';
import { ADMIN } from './constants';

test.describe('authentication', () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test('protected pages redirect to login', async ({ page }) => {
    await page.goto('/costs');
    await expect(page).toHaveURL(/\/login\?next=%2Fcosts/);
    await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
  });

  // Unguarded: a rejected login is a legitimate 401.
  unguarded('wrong password shows an error and stays on login', async ({ page }) => {
    await page.goto('/login');
    await page.getByPlaceholder('Enter username').fill(ADMIN.username);
    await page.getByPlaceholder('Enter password').fill('not-the-password');
    // The failed login legitimately returns 401.
    const resp = page.waitForResponse((r) => r.url().endsWith('/api/auth/login'));
    await page.getByRole('button', { name: 'Sign in' }).click();
    expect((await resp).status()).toBe(401);
    await expect(page.getByRole('alert')).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
  });

  test('valid credentials land on the dashboard and return to the requested page', async ({ page }) => {
    await page.goto('/login?next=%2Fcosts');
    await page.getByPlaceholder('Enter username').fill(ADMIN.username);
    await page.getByPlaceholder('Enter password').fill(ADMIN.password);
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page).toHaveURL(/\/costs/);
    await expect(page.getByRole('heading', { name: 'Cost explorer' })).toBeVisible();
  });
});
