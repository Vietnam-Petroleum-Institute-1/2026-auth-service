import { expect, test } from '@playwright/test';

import { ask, lastAssistantMessage, shot, widgets } from './helpers';

test('F10 host A embeds the canvas, exchanges bridge events and switches theme', async ({ page }) => {
  await page.goto('/host/operations');
  const frame = page.frameLocator('[data-testid="canvas-iframe"]');
  await expect(frame.locator('[data-ready="true"]')).toBeVisible();
  const log = page.getByTestId('bridge-log');
  await expect(log).toContainText('canvas:ready');
  await expect(log).toContainText('host:ready');
  await expect(log).toContainText('canvas:resize');

  await ask(page, 'Show actual and plan production by month for Site A in 2026', frame);
  await expect(widgets(frame, 'bar')).toHaveCount(1);

  await page.getByRole('button', { name: 'blueprint' }).click();
  await expect(frame.locator('[data-theme="blueprint"]')).toBeVisible();
  await expect(log).toContainText('host:theme');
  await shot(page, '10-host-operations-blueprint');
});

test('F10 host B uses the same canvas route with the Sales app only', async ({ page }) => {
  await page.goto('/host/sales');
  const frame = page.frameLocator('[data-testid="canvas-iframe"]');
  await expect(frame.locator('[data-ready="true"]')).toBeVisible();
  await expect(frame.getByRole('button', { name: 'Compare revenue by region' })).toBeVisible();
  await expect(frame.getByText(/production/i)).toHaveCount(0);

  await ask(page, 'Compare revenue by region', frame);
  await expect(widgets(frame, 'bar')).toContainText('5 rows');
  await ask(page, 'Add a KPI for average order value', frame);
  await expect(widgets(frame, 'kpi')).toHaveCount(1);

  await ask(page, 'Show actual production by month', frame);
  expect(await lastAssistantMessage(frame)).toContain('belongs to Operations Analytics');
  await expect(widgets(frame)).toHaveCount(2);
  await shot(page, '11-host-sales-isolation');
});

test('the canvas refuses to be framed by an origin outside the allow-list', async ({ request }) => {
  const response = await request.get('/canvas');
  expect(response.headers()['content-security-policy']).toContain("frame-ancestors 'self' http://localhost:3000");
});
