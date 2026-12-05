import { writeFileSync } from 'node:fs';

import { expect, test } from '@playwright/test';

import { ask, openCanvas, widgets } from './helpers';

const PROMPTS = [
  'Show actual and plan production by month for Site A in 2026',
  'Add a KPI showing total actual production',
  'Add a table showing monthly variance and variance percent',
  'Compare production by site in 2025',
  'Plan completion rate by product group in 2025',
  'Average inventory by product for the last 6 months',
];

test('browser-side cost of a six-widget canvas', async ({ page }) => {
  await openCanvas(page);
  const promptToWidgetMs: number[] = [];
  for (const [index, prompt] of PROMPTS.entries()) {
    const started = Date.now();
    await ask(page, prompt);
    await expect(widgets(page)).toHaveCount(index + 1);
    promptToWidgetMs.push(Date.now() - started);
  }
  await page.waitForTimeout(800);
  const heap = await page.evaluate(() => {
    const memory = (performance as Performance & { memory?: { usedJSHeapSize: number } }).memory;
    return memory ? Math.round(memory.usedJSHeapSize / 1024 / 1024) : null;
  });
  const nodes = await page.evaluate(() => document.getElementsByTagName('*').length);
  const sorted = [...promptToWidgetMs].sort((a, b) => a - b);
  const report = {
    widgets: PROMPTS.length,
    promptToWidgetMs,
    medianMs: sorted[Math.floor(sorted.length / 2)],
    maxMs: sorted[sorted.length - 1],
    usedJsHeapMb: heap,
    domNodes: nodes,
    note: 'Edge (Chromium) via Playwright, dev server; includes network + React render + ECharts draw.',
  };
  writeFileSync('../artifacts/benchmark/browser.json', JSON.stringify(report, null, 2));
  expect(report.maxMs).toBeLessThan(3000);
});
