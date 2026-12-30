#!/usr/bin/env node
/**
 * Export the Baietan H5 viewer as one self-contained offline HTML file.
 * Embeds all plates, landmark triplets, fabric band triplets, JS importmap
 * modules, and the template's 48-second MP3 into a single `index.html`.
 *
 * Usage:
 *   node baietan-diorama/tools/export_h5.mjs [output.html]
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadWorldData } from '../web/js/world_data.js';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const output = resolve(process.argv[2] || join(root, 'dist/index.html'));

const readText = (file) => readFileSync(join(root, file.replace(/^\//, '')), 'utf8');
const readBin = (file) => readFileSync(join(root, file.replace(/^\//, '')));

const world = await loadWorldData(async (url) => JSON.parse(readText(url)));

let images = 0;
const data = JSON.stringify(world, (_, value) => {
  if (typeof value !== 'string' || !value.startsWith('/assets/') || !value.endsWith('.png')) {
    return value;
  }
  images++;
  return 'data:image/png;base64,' + readBin(value).toString('base64');
}).replaceAll('<', '\\u003c');

// Bundle every reachable ES module under a stable importmap specifier.
const imports = {};
function addModule(name) {
  const id = 'city/' + name;
  if (id in imports) return id;
  imports[id] = null;
  const code = name === 'world_data.js'
    ? "export async function loadWorldData() { return JSON.parse(document.getElementById('city-data').textContent); }"
    : readText('web/js/' + name).replace(
        /\bfrom\s+['"]\.\/([\w.-]+\.js)['"]/g,
        (_, dep) => "from '" + addModule(dep) + "'"
      );
  imports[id] = 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
  return id;
}

const entry = addModule('main.js');
const html = readText('web/index.html')
  .replace(/data-track="(\/audio\/[\w.-]+\.mp3)"/, (_, file) =>
    'data-track="data:audio/mpeg;base64,' + readBin(file).toString('base64') + '"')
  .replace('<link rel="stylesheet" href="/web/style.css" />', () =>
    '<style>\n' + readText('web/style.css') + '\n</style>')
  .replace('<script type="module" src="/web/js/main.js"></script>', () => [
    '<!-- Guangzhou Baietan Pixel City · Map data © OpenStreetMap contributors (ODbL).',
    'Paper art adapted from Afterbloom Paper Diorama (CC BY 4.0). -->',
    '<script type="application/json" id="city-data">' + data + '</script>',
    '<script type="importmap">' + JSON.stringify({ imports }) + '</script>',
    '<script type="module">import "' + entry + '";</script>',
  ].join('\n'));

if (
  !html.includes('id="city-data"') ||
  !html.includes('<style>') ||
  !html.includes('data-track="data:audio/mpeg;base64,')
) {
  throw new Error('Unexpected H5 template: missing embedded city-data, style, or MP3 track');
}

mkdirSync(dirname(output), { recursive: true });
writeFileSync(output, html);
console.log(output, images, 'images,', Object.keys(imports).length, 'modules,', Buffer.byteLength(html), 'bytes');
