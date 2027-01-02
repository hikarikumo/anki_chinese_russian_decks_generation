import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const pkg = path.dirname(require.resolve('hanzi-writer-data'));
const out = path.resolve('public/data');
fs.mkdirSync(out, { recursive: true });
// Hanzi Writer data package ships one JSON file per character.
for (const name of fs.readdirSync(pkg)) {
  if (name.endsWith('.json') && name !== 'package.json') fs.copyFileSync(path.join(pkg, name), path.join(out, name));
}
console.log(`Copied Hanzi Writer stroke data to ${out}`);
