import { defineConfig } from '@playwright/test';

// Runs against the real FastAPI backend and Next.js app. Uses the system Microsoft Edge
// (channel "msedge") so no extra browser download is needed on this machine.
export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  outputDir: '../artifacts/playwright/raw',
  reporter: [
    ['list'],
    ['json', { outputFile: '../artifacts/playwright/results.json' }],
    ['html', { outputFolder: '../artifacts/playwright/report', open: 'never' }],
  ],
  use: {
    baseURL: 'http://localhost:3000',
    channel: 'msedge',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: '..\\backend\\.venv\\Scripts\\python.exe -m uvicorn src.main:app --app-dir ../backend --port 8000',
      url: 'http://localhost:8000/health',
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: 'pnpm dev',
      url: 'http://localhost:3000',
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
});
