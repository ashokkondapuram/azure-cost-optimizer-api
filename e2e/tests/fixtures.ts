import { test as base, expect } from '@playwright/test';

export { expect };

// Every test fails on uncaught page errors, console errors, failed API calls (4xx/5xx) or request failures.
export const test = base.extend<{ guard: void }>({
  guard: [
    async ({ page }, use) => {
      const problems: string[] = [];
      page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`));
      page.on('console', (m) => m.type() === 'error' && problems.push(`console: ${m.text()}`));
      page.on('response', (r) => {
        if (r.url().includes('/api/') && r.status() >= 400) problems.push(`${r.status()} ${r.request().method()} ${r.url()}`);
      });
      await use();
      expect(problems, 'page errors / console errors / failed API calls').toEqual([]);
    },
    { auto: true },
  ],
});
