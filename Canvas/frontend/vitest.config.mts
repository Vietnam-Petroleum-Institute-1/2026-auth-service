import { fileURLToPath } from 'node:url';

import react from '@vitejs/plugin-react';
import { configDefaults, defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  resolve: {
    // Same alias as tsconfig "paths"; without it every "@/..." import fails under Vitest.
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./vitest.setup.ts'],
    // ._* are macOS AppleDouble files shipped by the template; tests/e2e is Playwright's.
    exclude: [...configDefaults.exclude, '**/._*', 'tests/e2e/**'],
  },
});
