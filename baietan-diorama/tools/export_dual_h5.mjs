#!/usr/bin/env node
/**
 * Export the combined dual-scene Guangzhou offline single-file H5:
 *   `广州 · 新中轴` (default `#city-data`) ⇄ `广州 · 白鹅潭` (`#city-data-baietan`)
 *
 * Read-only inputs:
 *   - `gz-diorama/` (NEVER modified!)
 *   - `baietan-diorama/`
 *
 * Outputs:
 *   - `baietan-diorama/dist/guangzhou-dual.html` (or CLI arg 1)
 *   - `baietan-diorama/release/guangzhou-dual-h5.zip` (or CLI arg 2, ZIP root has ONLY `index.html`)
 *
 * Usage:
 *   node baietan-diorama/tools/export_dual_h5.mjs [output.html] [output.zip]
 */
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadWorldData as loadGzWorldData } from '../../gz-diorama/web/js/world_data.js';
import { loadWorldData as loadBaietanWorldData } from '../web/js/world_data.js';

const baietanRoot = dirname(dirname(fileURLToPath(import.meta.url)));
const repoRoot = dirname(baietanRoot);
const gzRoot = join(repoRoot, 'gz-diorama');

const outputHtml = resolve(process.argv[2] || join(baietanRoot, 'dist/guangzhou-dual.html'));
const outputZip = resolve(process.argv[3] || join(baietanRoot, 'release/guangzhou-dual-h5.zip'));

const readText = (baseDir, rel) => readFileSync(join(baseDir, rel.replace(/^\//, '')), 'utf8');
const readBin = (baseDir, rel) => readFileSync(join(baseDir, rel.replace(/^\//, '')));

function serializeSceneInline(world, assetBaseDir) {
  let images = 0;
  const json = JSON.stringify(world, (_, value) => {
    if (typeof value !== 'string' || !value.startsWith('/assets/') || !value.endsWith('.png')) {
      return value;
    }
    images++;
    return 'data:image/png;base64,' + readBin(assetBaseDir, value).toString('base64');
  }).replaceAll('<', '\\u003c');
  return { json, images };
}

// 1. Load & serialize BOTH real cities read-only
const [gzWorld, baietanWorld] = await Promise.all([
  loadGzWorldData(async (url) => JSON.parse(readText(gzRoot, url))),
  loadBaietanWorldData(async (url) => JSON.parse(readText(baietanRoot, url))),
]);

const gzScene = serializeSceneInline(gzWorld, gzRoot);
const baietanScene = serializeSceneInline(baietanWorld, baietanRoot);

// 2. Bundle every reachable ES module cleanly under scoped importmap IDs
const imports = {};

function addModuleFromFile(id, absPath, resolveDep) {
  if (id in imports) return id;
  imports[id] = null; // Reserve slot before recursing
  const raw = readFileSync(absPath, 'utf8');
  const rewritten = raw.replace(
    /\bfrom\s+['"](\.[^'"]+\.js)['"]/g,
    (_, relSpec) => {
      const target = resolveDep(relSpec, absPath);
      const depId = addModuleFromFile(target.id, target.absPath, target.resolveDep);
      return `from '${depId}'`;
    }
  );
  imports[id] = 'data:text/javascript;base64,' + Buffer.from(rewritten).toString('base64');
  return id;
}

const makeNamespaceResolver = (prefix, dirAbs) => function resolveNs(relSpec) {
  const clean = relSpec.replace(/^\.\//, '');
  if (clean.includes('/')) {
    throw new Error(`Unexpected nested relative import ${relSpec} inside ${prefix}`);
  }
  return {
    id: `${prefix}/${clean}`,
    absPath: join(dirAbs, clean),
    resolveDep: resolveNs,
  };
};

const gzJsDir = join(gzRoot, 'web/js');
const baietanJsDir = join(baietanRoot, 'web/js');
const dualDir = join(baietanRoot, 'web/dual');

const resolveGz = makeNamespaceResolver('gz', gzJsDir);
const resolveBaietan = makeNamespaceResolver('baietan', baietanJsDir);
const resolveCity = makeNamespaceResolver('city', baietanJsDir);

function resolveDual(relSpec, fromAbs) {
  const targetAbs = resolve(dirname(fromAbs), relSpec);
  if (targetAbs.startsWith(dualDir + sep)) {
    const file = targetAbs.slice(dualDir.length + 1);
    return { id: `dual/${file}`, absPath: targetAbs, resolveDep: resolveDual };
  }
  if (targetAbs === join(baietanJsDir, 'camera.js')) {
    return { id: 'city/camera.js', absPath: targetAbs, resolveDep: resolveCity };
  }
  if (targetAbs.startsWith(gzJsDir + sep)) {
    const file = targetAbs.slice(gzJsDir.length + 1);
    return { id: `gz/${file}`, absPath: targetAbs, resolveDep: resolveGz };
  }
  if (targetAbs.startsWith(baietanJsDir + sep)) {
    const file = targetAbs.slice(baietanJsDir.length + 1);
    return { id: `baietan/${file}`, absPath: targetAbs, resolveDep: resolveBaietan };
  }
  throw new Error(`Unmapped dual import ${relSpec} -> ${targetAbs}`);
}

const entryId = addModuleFromFile('dual/main.js', join(dualDir, 'main.js'), resolveDual);

// 3. Read both real MP3 tracks read-only
const gzTrackB64 = readBin(gzRoot, 'assets/music/pearl-river-48s.mp3').toString('base64');

// 4. Assemble single self-contained offline HTML
const html = readText(baietanRoot, 'web/dual/index.html')
  .replace(
    'data-track="/gz-assets/music/pearl-river-48s.mp3"',
    () => `data-track="data:audio/mpeg;base64,${gzTrackB64}"`
  )
  .replace(
    /data-track="(\/audio\/[\w.-]+\.mp3)"/,
    (_, file) => `data-track="data:audio/mpeg;base64,${readBin(baietanRoot, file).toString('base64')}"`
  )
  .replace(
    '<link rel="stylesheet" href="/web/dual/style.css" />',
    () => '<style>\n' + readText(baietanRoot, 'web/dual/style.css') + '\n</style>'
  )
  .replace(
    '<script type="module" src="/web/dual/main.js"></script>',
    () => [
      '<!-- Guangzhou Dual Pixel City (New Central Axis + Baietan) · Map data © OpenStreetMap contributors (ODbL).',
      'Paper art adapted from Afterbloom Paper Diorama (CC BY 4.0). -->',
      `<script type="application/json" id="city-data">${gzScene.json}</script>`,
      `<script type="application/json" id="city-data-baietan">${baietanScene.json}</script>`,
      `<script type="importmap">${JSON.stringify({ imports })}</script>`,
      `<script type="module">import "${entryId}";</script>`,
    ].join('\n')
  );

if (
  !html.includes('id="city-data"') ||
  !html.includes('id="city-data-baietan"') ||
  !html.includes('<style>') ||
  (html.match(/data-track="data:audio\/mpeg;base64,/g) || []).length !== 2
) {
  throw new Error('Unexpected dual H5 template: missing scenes, style, or 2 embedded MP3 tracks');
}

mkdirSync(dirname(outputHtml), { recursive: true });
writeFileSync(outputHtml, html);

// 5. Package deterministic ZIP whose root contains ONLY `index.html` (byte-identical to outputHtml)
mkdirSync(dirname(outputZip), { recursive: true });
execFileSync('python3', [
  '-B',
  '-c',
  `
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

html_path, zip_path = Path(sys.argv[1]), Path(sys.argv[2])
content = html_path.read_bytes()
with ZipFile(zip_path, "w") as z:
    info = ZipInfo("index.html")
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    z.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)
with ZipFile(zip_path) as z:
    assert z.namelist() == ["index.html"], f"Bad zip entries: {z.namelist()}"
    assert z.read("index.html") == content, "ZIP index.html is not byte-identical to HTML"
`,
  outputHtml,
  outputZip,
], { stdio: 'inherit' });

const htmlBytes = Buffer.byteLength(html);
const zipBytes = readFileSync(outputZip).length;
console.log(
  `OK    ${outputHtml}\n` +
  `      gz=${gzScene.images} imgs, baietan=${baietanScene.images} imgs, ` +
  `${Object.keys(imports).length} modules, 2 tracks, ${htmlBytes.toLocaleString()} bytes\n` +
  `OK    ${outputZip}  ${zipBytes.toLocaleString()} bytes (index.html byte-identical)`
);
