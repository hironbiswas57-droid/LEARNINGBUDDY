import { cp, mkdir, rm } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const output = resolve(root, 'vercel-output');

if (!output.startsWith(`${root}/`) && !output.startsWith(`${root}\\`)) {
  throw new Error('Refusing to write Vercel output outside the repository.');
}

await rm(output, { recursive: true, force: true });
await mkdir(resolve(output, 'workspace'), { recursive: true });
await cp(resolve(root, 'index.html'), resolve(output, 'index.html'));
await cp(resolve(root, 'static/react-build/index.html'), resolve(output, 'workspace/index.html'));
await cp(resolve(root, 'assets'), resolve(output, 'assets'), { recursive: true });
await cp(resolve(root, 'static/react-build'), resolve(output, 'react-build'), { recursive: true });
await cp(resolve(root, 'static/manifest.webmanifest'), resolve(output, 'manifest.webmanifest'));
await cp(resolve(root, 'static/learnmate-sw.js'), resolve(output, 'learnmate-sw.js'));
await cp(resolve(root, 'static/robots.txt'), resolve(output, 'robots.txt'));
await cp(resolve(root, 'static/sitemap.xml'), resolve(output, 'sitemap.xml'));

console.log(`Vercel static output prepared at ${output}`);
