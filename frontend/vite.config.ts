import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { resolve } from 'node:path';

const root = import.meta.dirname;

export default defineConfig({
  root,
  plugins: [react()],
  base: '/react-build/',
  server: { proxy: { '/api': 'http://127.0.0.1:8000', '/assets': 'http://127.0.0.1:8000' } },
  build: { outDir: resolve(root, '../static/react-build'), emptyOutDir: true, target: 'es2022' },
  test: { environment: 'jsdom', include: ['tests/**/*.test.{ts,tsx}'] },
});
