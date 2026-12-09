import {copyFile, mkdir, readFile, writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';

const dir = new URL('./', import.meta.url);
const destino = new URL('../marca/static/sterak-ui/', dir);
const vendor = new URL('vendor/', destino);
await mkdir(vendor, {recursive: true});

const vendorizados = {
  'caveat.woff2': '@fontsource/caveat/files/caveat-latin-700-normal.woff2',
  'OFL-Caveat.txt': '@fontsource/caveat/LICENSE',
  'inter.woff2': '@fontsource-variable/inter/files/inter-latin-wght-normal.woff2',
  'fraunces.woff2': '@fontsource-variable/fraunces/files/fraunces-latin-standard-normal.woff2',
  'sweetalert2.min.js': 'sweetalert2/dist/sweetalert2.min.js',
  'sweetalert2.min.css': 'sweetalert2/dist/sweetalert2.min.css',
  'OFL-Inter.txt': '@fontsource-variable/inter/LICENSE',
  'OFL-Fraunces.txt': '@fontsource-variable/fraunces/LICENSE',
  'MIT-SweetAlert2.txt': 'sweetalert2/LICENSE',
  'ISC-Lucide.txt': 'lucide-static/LICENSE',
};
for (const [nombre, ruta] of Object.entries(vendorizados)) {
  const original = new URL('node_modules/' + ruta, dir);
  const archivo = new URL(nombre, vendor);
  if (nombre.endsWith('.txt')) await writeFile(archivo, (await readFile(original, 'utf8')).trimEnd() + '\n');
  else await copyFile(original, archivo);
}

const iconos = ['wifi', 'shopping-bag', 'layout-grid', 'search', 'chevron-down',
  'settings', 'clipboard-list', 'message-circle', 'download', 'x', 'wallet',
  'circle-alert', 'refresh-cw', 'eye', 'eye-off', 'printer', 'menu', 'check',
  'table-2', 'receipt', 'ellipsis', 'chevron-right', 'history', 'store', 'bell',
  'smartphone', 'log-out'];
const simbolos = [];
for (const nombre of iconos) {
  const archivo = new URL('node_modules/lucide-static/icons/' + nombre + '.svg', dir);
  const svg = await readFile(archivo, 'utf8');
  const interior = svg.slice(svg.indexOf('>', svg.indexOf('<svg')) + 1, svg.lastIndexOf('</svg>')).trim();
  simbolos.push('<symbol id="' + nombre + '" viewBox="0 0 24 24">' + interior + '</symbol>');
}
await writeFile(new URL('iconos.svg', vendor), '<svg xmlns="http://www.w3.org/2000/svg">' + simbolos.join('') + '</svg>\n');

const windows = process.platform === 'win32';
const bin = new URL('node_modules/.bin/lightningcss' + (windows ? '.cmd' : ''), dir);
const compilation = spawnSync(windows ? 'cmd.exe' : fileURLToPath(bin),
  [...(windows ? ['/d', '/s', '/c', 'node_modules\\.bin\\lightningcss.cmd'] : []),
    '--bundle', '--minify', '--targets', '>= 0.25%',
    '--output-file', '../marca/static/sterak-ui/sterak-ui.min.css', 'design-system/index.css'],
  {cwd: fileURLToPath(dir), stdio: 'inherit'});
if (compilation.error) throw compilation.error;
if (compilation.status !== 0) process.exit(compilation.status || 1);

// Timbre breve para el tablero de cocina, disponible con la red desconectada.
const frecuencia = 16000;
const muestras = 4160;
const audio = Buffer.alloc(44 + muestras * 2);
audio.write('RIFF', 0);
audio.writeUInt32LE(audio.length - 8, 4);
audio.write('WAVEfmt ', 8);
audio.writeUInt32LE(16, 16);
audio.writeUInt16LE(1, 20);
audio.writeUInt16LE(1, 22);
audio.writeUInt32LE(frecuencia, 24);
audio.writeUInt32LE(frecuencia * 2, 28);
audio.writeUInt16LE(2, 32);
audio.writeUInt16LE(16, 34);
audio.write('data', 36);
audio.writeUInt32LE(muestras * 2, 40);
for (let i = 0; i < muestras; i++) {
  const t = i / frecuencia;
  const fade = Math.min(t / 0.016, 1) * (1 - i / muestras) ** 2;
  const notes = Math.sin(2 * Math.PI * 880 * t) + Math.sin(2 * Math.PI * 1318 * t) / 3;
  audio.writeInt16LE(Math.round(7000 * fade * notes), 44 + i * 2);
}
await writeFile(new URL('timbre.wav', destino), audio);
