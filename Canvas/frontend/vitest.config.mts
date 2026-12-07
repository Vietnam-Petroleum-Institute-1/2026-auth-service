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
    // ._* are macOS AppleDouble files written by the exFAT drive the repository lives on.
    exclude: [...configDefaults.exclude, '**/._*'],
  },
});
