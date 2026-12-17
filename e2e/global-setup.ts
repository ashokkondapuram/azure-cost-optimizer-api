import { chromium, request, type FullConfig } from '@playwright/test';
import { ADMIN, PROD_SUB } from './tests/constants';

// Waits for the stack, seeds mock data once (idempotent), then saves a logged-in browser state.
export default async function globalSetup(config: FullConfig) {
  const baseURL = config.projects[0].use.baseURL!;
  const api = await request.newContext({ baseURL });

  await pollUntil('gateway login', async () => {
    const r = await api.post('/api/auth/login', { data: ADMIN }).catch(() => null);
    return !!r && r.ok();
  }, 180_000);
  const { access_token } = await (await api.post('/api/auth/login', { data: ADMIN })).json();
  const headers = { Authorization: `Bearer ${access_token}` };

  await api.post('/api/resources/subscriptions/sync', { headers, timeout: 120_000 });
  const seeded = async () => {
    const r = await api.get(`/api/optimize/findings/summary?subscription_id=${PROD_SUB}`, { headers });
    return r.ok() && (await r.json()).total_estimated_savings_usd > 0;
  };
  if (!(await seeded())) {
    const r = await api.post(`/api/sync/full?subscription_id=${PROD_SUB}&force=true`, { headers });
    if (!r.ok()) throw new Error(`sync/full failed: ${r.status()}`);
    await pollUntil('mock data seeded (findings present)', seeded, 600_000);
  }

  const browser = await chromium.launch();
  const page = await browser.newPage({ baseURL });
  await page.goto('/login');
  await page.getByPlaceholder('Enter username').fill(ADMIN.username);
  await page.getByPlaceholder('Enter password').fill(ADMIN.password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL(/\/dashboard/);
  await page.getByLabel('Active subscription').selectOption(PROD_SUB);
  await page.waitForFunction((id) => Object.values(localStorage).some((v) => v.includes(id)), PROD_SUB);
  await page.context().storageState({ path: '.auth/state.json' });
  await browser.close();
}

async function pollUntil(what: string, fn: () => Promise<boolean>, timeoutMs: number) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    if (await fn().catch(() => false)) return;
    await new Promise((r) => setTimeout(r, 3000));
  }
  throw new Error(`Timed out waiting for ${what}`);
}
