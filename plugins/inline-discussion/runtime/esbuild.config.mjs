// esbuild.config.mjs
import { build } from 'esbuild';
import { copyFile, mkdir, rm } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const distDir = join(__dirname, 'dist');

await rm(distDir, { recursive: true, force: true });
await mkdir(distDir, { recursive: true });

// Keep runtime deps external so they resolve from the installed node_modules/
// at launch time. Bundling these triggers dynamic-require issues.
const SERVER_EXTERNALS = [
  '@anthropic-ai/claude-agent-sdk',
  'marked',
  'highlight.js',
  'isomorphic-dompurify',
  'jsdom',
];

// Backend bundle
await build({
  entryPoints: [join(__dirname, 'src/server.ts')],
  outfile: join(distDir, 'server.js'),
  bundle: true,
  platform: 'node',
  target: 'node20',
  format: 'esm',
  banner: { js: "import { createRequire } from 'module';const require = createRequire(import.meta.url);" },
  external: SERVER_EXTERNALS,
});

// Small CLI bundle used by the discuss skill to discover running Codex
// sessions through the generic app-server protocol.
await build({
  entryPoints: [join(__dirname, 'src/session-control.ts')],
  outfile: join(distDir, 'session-control.js'),
  bundle: true,
  platform: 'node',
  target: 'node20',
  format: 'esm',
});

// Frontend bundle — dompurify (not isomorphic-dompurify) bundled into client
await build({
  entryPoints: [join(__dirname, 'src/task-control.ts')],
  outfile: join(distDir, 'task-control.js'),
  bundle: true,
  platform: 'node',
  target: 'node20',
  format: 'esm',
});

await build({
  entryPoints: [join(__dirname, 'src/hosted-panel.ts')],
  outfile: join(distDir, 'hosted-panel.js'),
  bundle: true,
  platform: 'node',
  target: 'node20',
  format: 'esm',
  banner: { js: "import { createRequire } from 'module';const require = createRequire(import.meta.url);" },
  external: [...SERVER_EXTERNALS, './server.js'],
});

await build({
  entryPoints: [join(__dirname, 'src/web/app.ts')],
  outdir: distDir,
  splitting: true,
  chunkNames: 'chunks/[name]-[hash]',
  bundle: true,
  platform: 'browser',
  target: 'es2022',
  format: 'esm',
});

// Static files
await copyFile(join(__dirname, 'src/web/index.html'), join(distDir, 'index.html'));
await copyFile(join(__dirname, 'src/web/app.css'), join(distDir, 'app.css'));
await copyFile(join(__dirname, 'src/web/favicon.svg'), join(distDir, 'favicon.svg'));

for (const font of ['XkodrAile-Regular.woff2', 'IosevkaTermNFM-Medium.woff2']) {
  await copyFile(join(__dirname, 'src/web', font), join(distDir, font));
}

console.log('dist/ rebuilt');
