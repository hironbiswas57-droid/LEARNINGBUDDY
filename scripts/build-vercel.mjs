// Gathers everything Vercel serves into vercel-output. The API itself runs on Render.
import { cp, mkdir, rm } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const output = resolve(root, 'vercel-output');
const FILES = {
  'index.html': 'index.html',
  'assets': 'assets',
  'static/react-build/index.html': 'workspace/index.html',
  'static/react-build': 'react-build',
  'static/manifest.webmanifest': 'manifest.webmanifest',
  'static/learnmate-sw.js': 'learnmate-sw.js',
  'static/robots.txt': 'robots.txt',
  'static/sitemap.xml': 'sitemap.xml',
  'static/404.html': '404.html',
  'static/docs.html': 'docs.html',
  'docs/research': 'research',
  'docs/architecture.md': 'architecture.md',
  'data/research-data.json': 'data/research-data.json',
};

await rm(output, { recursive: true, force: true });
for (const [from, to] of Object.entries(FILES)) {
  await mkdir(dirname(resolve(output, to)), { recursive: true });
  await cp(resolve(root, from), resolve(output, to), { recursive: true });
}
console.log(`Vercel static output prepared at ${output}`);
