import { expect, test } from '@playwright/test';

import { ask, lastAssistantMessage, openCanvas, shot, widgets } from './helpers';

test.describe.configure({ mode: 'serial' });

test('F1 opens an empty canvas with the console ready', async ({ page }) => {
  await openCanvas(page);
  await expect(widgets(page)).toHaveCount(0);
  await expect(page.getByText('Start with one of these')).toBeVisible();
  await shot(page, '01-empty-canvas');
});

test('F2–F8 right-click → ask → governed SQL → chart, KPI, table, edits and explanation', async ({ page }) => {
  await openCanvas(page);

  // F2: right-click on empty space opens the canvas menu.
  await page.locator('.react-flow__pane').click({ button: 'right', position: { x: 260, y: 200 } });
  await expect(page.getByRole('menu', { name: 'Canvas menu' })).toBeVisible();
  await shot(page, '02-context-menu');
  await page.getByRole('menuitem', { name: /Ask AI here/ }).click();
  await expect(page.getByText(/Place at \(/)).toBeVisible();

  // F3–F5: planner → QueryPlan → real SQL → chart.
  await ask(page, 'Show actual and plan production by month for Site A in 2026');
  await expect(widgets(page, 'bar')).toHaveCount(1);
  await expect(widgets(page, 'bar')).toContainText('12 rows');
  await page.getByRole('button', { name: /Run log/ }).click();
  await page.getByRole('tab', { name: 'SQL' }).click();
  await expect(page.getByText(/FROM production_daily AS f/)).toBeVisible();
  await expect(page.getByText(/:p_start/).first()).toBeVisible();
  await shot(page, '03-chart-with-sql-run-log');
  await page.getByRole('tab', { name: 'Stages' }).click();
  await expect(page.getByText('query.execute')).toBeVisible();
  await page.getByRole('button', { name: /Run log/ }).click();

  // F6: KPI and table from the same context.
  await ask(page, 'Add a KPI showing total actual production');
  await expect(widgets(page, 'kpi')).toHaveCount(1);
  await expect(page.getByTestId('kpi-value')).toContainText('3,594,950');
  await ask(page, 'Add a table showing monthly variance and variance percent');
  await expect(widgets(page, 'table')).toHaveCount(1);
  await expect(widgets(page, 'table')).toContainText('Variance %');
  await shot(page, '04-kpi-and-table');

  // F7: change chart type (no SQL), change filter (re-run), change period on one widget.
  await ask(page, 'Change the first chart to a line chart');
  await expect(widgets(page, 'line')).toHaveCount(1);
  expect(await lastAssistantMessage(page)).toContain('No SQL re-run needed');
  await ask(page, 'Filter to product DO only');
  await expect(widgets(page)).toHaveCount(3);
  await expect(widgets(page, 'line')).toContainText('Product: Diesel oil');
  await expect(page.getByTestId('kpi-value')).toContainText('1,747,788');
  await shot(page, '05-type-and-filter-changed');

  // F8: right-click a widget and continue the analysis from it.
  await widgets(page, 'line').locator('h3').click({ button: 'right' });
  await expect(page.getByRole('menu', { name: 'Widget menu' })).toBeVisible();
  await shot(page, '06-widget-context-menu');
  await page.getByRole('menuitem', { name: /Ask about this widget/ }).click();
  await expect(page.getByText(/About: Actual vs plan production/)).toBeVisible();
  await ask(page, 'Show 2025 instead');
  await expect(widgets(page, 'line')).toContainText('2025');
  await ask(page, 'Explain which months missed plan');
  await expect(widgets(page, 'insight')).toHaveCount(1);
  await expect(widgets(page, 'insight')).toContainText('missed plan');
  await page.getByRole('button', { name: 'Fit View' }).click();
  await shot(page, '07-period-change-and-insight');
});

test('asks for clarification instead of inventing data', async ({ page }) => {
  await openCanvas(page);
  await ask(page, 'Show production for a product that does not exist');
  await expect(widgets(page)).toHaveCount(0);
  expect(await lastAssistantMessage(page)).toContain("couldn't find the product");
  await expect(page.getByRole('button', { name: 'Diesel oil (DO)' })).toBeVisible();
  await ask(page, 'Show revenue by month for 2026');
  expect(await lastAssistantMessage(page)).toContain('belongs to Sales Analytics');
  await ask(page, 'SELECT * FROM site; DROP TABLE site');
  expect(await lastAssistantMessage(page)).toContain("can't run SQL");
  await expect(widgets(page)).toHaveCount(0);
  await shot(page, '08-clarifications');
});

test('F9 saves the canvas and reopens it with re-run queries', async ({ page }) => {
  await openCanvas(page);
  await ask(page, 'Compare production by site in 2025');
  await ask(page, 'Add a KPI showing total actual production');
  await page.getByLabel('Sheet title').fill('E2E saved canvas');
  await page.getByRole('button', { name: 'Save canvas' }).click();
  await expect(page.getByTestId('save-state')).toHaveText('Saved');
  await expect(page).toHaveURL(/canvas=[a-f0-9]{32}/);
  const savedUrl = page.url();

  await page.goto('/canvas?app=operations');
  await expect(page.locator('[data-ready="true"]')).toBeVisible();
  await expect(widgets(page)).toHaveCount(0);

  const reruns = page.waitForResponse((r) => r.url().includes('/api/v1/query-runs'));
  await page.goto(savedUrl);
  await reruns;
  await expect(widgets(page)).toHaveCount(2);
  await expect(page.getByLabel('Sheet title')).toHaveValue('E2E saved canvas');
  await expect(widgets(page, 'bar')).toContainText('4 rows');
  await expect(page.getByText('stale')).toHaveCount(0);
  await shot(page, '09-reopened-canvas');

  await page.getByRole('button', { name: 'Open', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText('E2E saved canvas');
  await shot(page, '09b-open-dialog');
});

test('viewer can open the canvas but cannot ask or save', async ({ page }) => {
  await openCanvas(page, 'app=sales&user=vy.viewer');
  await expect(page.locator('#console-input')).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Save canvas' })).toBeDisabled();
  await expect(page.getByText('Vy (Viewer)')).toBeVisible();
});
