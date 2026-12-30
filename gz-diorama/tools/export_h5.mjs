#!/usr/bin/env node
/**
 * Export the H5 viewer as one offline HTML file. Use the normal world loader
 * at build time to include exactly the art and data the active district uses.
 * Run with Node 24: node gz-diorama/tools/export_h5.mjs [output.html]
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadWorldData } from '../web/js/world_data.js';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const output = resolve(process.argv[2] || join(root, 'proof/guangzhou_h5.html'));
const read = file => readFileSync(join(root, file), 'utf8');
const world = await loadWorldData(file => JSON.parse(read(file)));
let images = 0;
const data = JSON.stringify(world, (_, value) => {
  if (typeof value !== 'string' || !value.startsWith('/assets/') || !value.endsWith('.png')) return value;
  images++;
  return 'data:image/png;base64,' + readFileSync(join(root, value)).toString('base64');
}).replaceAll('<', '\\u003c');

// Give each ES module one stable specifier so shared dependencies run once.
// Relative imports cannot be resolved against a data: URL.
const imports = {};
function addModule(name) {
  const id = 'city/' + name;
  if (id in imports) return id;
  imports[id] = null;
  const code = name === 'world_data.js'
    ? "export async function loadWorldData() { return JSON.parse(document.getElementById('city-data').textContent); }"
    : read('web/js/' + name).replace(/\bfrom\s+['"]\.\/([\w.-]+\.js)['"]/g,
      (_, dep) => "from '" + addModule(dep) + "'");
  imports[id] = 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
  return id;
}

const entry = addModule('main.js');
const html = read('web/index.html')
  .replace(/data-track="(\/assets\/music\/[\w.-]+\.mp3)"/, (_, file) =>
    'data-track="data:audio/mpeg;base64,' + readFileSync(join(root, file)).toString('base64') + '"')
  .replace('<link rel="stylesheet" href="/web/style.css" />', () => '<style>\n' + read('web/style.css') + '\n</style>')
  .replace('<script type="module" src="/web/js/main.js"></script>', () => [
    '<!-- Guangzhou Pixel City · Map data © OpenStreetMap contributors (ODbL).',
    'Paper art adapted from Afterbloom Paper Diorama (CC BY 4.0). -->',
    '<script type="application/json" id="city-data">' + data + '</script>',
    '<script type="importmap">' + JSON.stringify({ imports }) + '</script>',
    '<script type="module">import "' + entry + '";</script>',
  ].join('\n'));
if (!html.includes('id="city-data"') || !html.includes('<style>') ||
    !html.includes('data-track="data:audio/mpeg;base64,')) throw Error('Unexpected H5 template');
writeFileSync(output, html);
console.log(output, images, 'images,', Object.keys(imports).length, 'modules,', Buffer.byteLength(html), 'bytes');
