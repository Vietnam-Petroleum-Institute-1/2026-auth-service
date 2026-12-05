import { expect, FrameLocator, Page } from '@playwright/test';

export const SHOTS = '../artifacts/screenshots';

type Scope = Page | FrameLocator;

export async function openCanvas(page: Page, query = 'app=operations'): Promise<void> {
  await page.goto(`/canvas?${query}`);
  await expect(page.locator('[data-ready="true"]')).toBeVisible();
}

/** Types into the console and waits for the governed agent run to come back. */
export async function ask(page: Page, prompt: string, scope: Scope = page): Promise<void> {
  const input = scope.locator('#console-input');
  await input.fill(prompt);
  const response = page.waitForResponse(
    (r) => r.url().includes('/api/v1/agent-runs') && r.request().method() === 'POST',
  );
  await input.press('Enter');
  expect((await response).status()).toBe(201);
  await expect(scope.getByText('Planning → validating → running SQL…')).toHaveCount(0);
}

export function widgets(scope: Scope, type?: string) {
  return scope.locator(type ? `[data-testid="widget"][data-widget-type="${type}"]` : '[data-testid="widget"]');
}

export async function lastAssistantMessage(scope: Scope): Promise<string> {
  return (await scope.getByTestId('assistant-message').last().textContent()) ?? '';
}

export async function shot(page: Page, name: string): Promise<void> {
  await page.waitForTimeout(400); // let ECharts finish its entry animation
  await page.screenshot({ path: `${SHOTS}/${name}.png` });
}
