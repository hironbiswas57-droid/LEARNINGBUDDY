import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [react()],
  base: '/react-build/',
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000', '/assets': 'http://127.0.0.1:8000' },
  },
  build: {
    outDir: resolve(here, '../static/react-build'),
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: { output: { entryFileNames: 'learnmate.js', assetFileNames: 'learnmate[extname]' } },
  },
});
