/** Fails when the workspace grows past what a slow phone connection should have to download. Sizes are compressed. */
import { readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { gzipSync } from 'node:zlib';

const folder = resolve(import.meta.dirname, '../../static/react-build');
const size = file => gzipSync(readFileSync(resolve(folder, file))).length / 1000;
const page = readFileSync(resolve(folder, 'index.html'), 'utf8');
const first = [...page.matchAll(/\/react-build\/(assets\/[^"]+)/g)].map(match => match[1]);
const screens = readdirSync(resolve(folder, 'assets')).map(name => `assets/${name}`).filter(name => !first.includes(name));
const checks = [['First visit', first.reduce((sum, file) => sum + size(file), 0), 145], ...screens.map(file => [file, size(file), 12])];
for (const [name, kilobytes, limit] of checks) if (name === 'First visit' || kilobytes > limit) console.log(`${name}: ${kilobytes.toFixed(1)} kB of ${limit} kB`);
if (checks.some(([, kilobytes, limit]) => kilobytes > limit)) { console.error('Too large. Load the new code only on the screen that needs it, or raise the limit on purpose.'); process.exit(1); }
