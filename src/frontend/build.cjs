const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const root = __dirname;
const source = path.join(root, 'src');
const portal = process.argv.slice(2).includes('--portal');
if (process.argv.slice(2).some(arg => arg !== '--portal')) throw Error('Unknown build argument');
const destination = portal ? path.resolve(root, '../portal/frontend/dist') : path.join(root, 'dist');
const statePath = path.join(root, portal ? '.portal-build-state.json' : '.build-state.json');
const lstatOrNull = file => { try { return fs.lstatSync(file); } catch (error) { if (error.code === 'ENOENT') return null; throw error; } };
const assertRegular = file => {
  const stat = lstatOrNull(file);
  if (stat && (!stat.isFile() || stat.isSymbolicLink())) throw Error(`Unsafe file: ${file}`);
  return stat;
};
const sourceStat = lstatOrNull(source);
if (!sourceStat || !sourceStat.isDirectory() || sourceStat.isSymbolicLink() || fs.realpathSync(source) !== path.resolve(source)) throw Error(`Unsafe source directory: ${source}`);
assertRegular(statePath);
const baselinePath = path.join(root, 'baseline-manifest.json');
const baseline = assertRegular(baselinePath) ? JSON.parse(fs.readFileSync(baselinePath, 'utf8')) : {};
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
const walk = (dir, rel = '') => fs.readdirSync(dir, { withFileTypes: true }).sort((a,b) => a.name.localeCompare(b.name)).flatMap(entry => {
  const name = path.join(rel, entry.name);
  if (entry.isSymbolicLink()) throw Error(`Symlinks are not supported: ${name}`);
  if (entry.isDirectory()) {
    const child = walk(path.join(dir, entry.name), name);
    if (!child.length) throw Error(`Empty directory is not a managed build output: ${name}`);
    return child;
  }
  if (!entry.isFile()) throw Error(`Unsupported file: ${name}`);
  return [name.replaceAll('\\', '/')];
});
const inventory = dir => Object.fromEntries(walk(dir).map(name => [name, hash(fs.readFileSync(path.join(dir, name)))]));
const same = (a,b) => JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());
const ensureDir = dir => {
  if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
  if (fs.lstatSync(dir).isSymbolicLink() || fs.realpathSync(dir) !== path.resolve(dir)) throw Error(`Unsafe output directory: ${dir}`);
};

// Never replace an existing directory unless every file is a previous build output.
ensureDir(path.dirname(destination));
let previous = {};
if (lstatOrNull(destination)) {
  if (fs.lstatSync(destination).isSymbolicLink() || !assertRegular(statePath)) throw Error('Unmanaged build output: back it up before building');
  const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));
  if (state.destination !== destination || !same(inventory(destination), state.files)) throw Error('Build output changed; refusing to overwrite');
  previous = state.files;
}
const files = new Map(walk(source).map(name => [name, fs.readFileSync(path.join(source, name))]));
const sep = Buffer.from('\n;\n');
for (const [target, modules] of [['pages/aws-native.js', ['punch-list.js','punch-integration.js','screen-router.js','daily-photo.js']], ['pages/field-api.js', ['punch-list.js','punch-integration.js','daily-photo.js','field-ai.js','field-notifications.js','field-submission.js']], ['site-chat.js', ['site-chat-language.js']], ['aws-connection.js', ['photo-loader.js']]]) {
  const body = files.get(target);
  if (!body || modules.some(name => !files.has(name))) throw Error(`Missing bundle source: ${target}`);
  if (body.subarray(0, files.get(modules[0]).length).equals(files.get(modules[0]))) throw Error(`Bundle body already contains module: ${target}`);
  files.set(target, Buffer.concat([...modules.flatMap(name => [files.get(name), sep]), body]));
}
files.set('aws-native.css', Buffer.concat([files.get('aws-native.css'),Buffer.from('\n'),files.get('punch-list.css'),Buffer.from('\n'),files.get('punch-integration.css')]));
for (const [name, data] of files) {
  if (!/^aws-.*\.html$/.test(name)) continue;
  let html = data.toString('utf8');
  html = html.replace(/\b(src|href)=(['"])([^'"#]+)\2/g, (all, attr, quote, url) => {
    if (/^(?:[a-z]+:|\/\/|\/|#)/i.test(url)) return all;
    const [filename, query] = url.split('?');
    if (!/\.(?:js|css)$/i.test(filename)) return all;
    const resolved = path.posix.normalize(path.posix.join(path.posix.dirname(name), filename));
    if (resolved.startsWith('../') || !files.has(resolved)) throw Error(`Missing or unsafe asset ${url} in ${name}`);
    const current = hash(files.get(resolved));
    if (!baseline[resolved] || baseline[resolved].sha256 !== current) {
      const params = new URLSearchParams(query || '');
      params.set('v', current.slice(0, 12));
      return `${attr}=${quote}${filename}?${params}${quote}`;
    }
    return all;
  });
  files.set(name, Buffer.from(html));
}
const parent = path.dirname(destination);
const stage = fs.mkdtempSync(path.join(parent, '.aloha-stage-'));
let old;
try {
  for (const [name, data] of files) {
    const target = path.join(stage, ...name.split('/'));
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, data);
  }
  const result = inventory(stage);
  // Prepare state before replacing output; the final rename commits it atomically.
  const nextState = path.join(root, `.aloha-state-${crypto.randomBytes(12).toString('hex')}.tmp`);
  fs.writeFileSync(nextState, JSON.stringify({destination, files: result}, null, 2), {flag:'wx'});
  if (fs.existsSync(destination)) {
    old = fs.mkdtempSync(path.join(parent, '.aloha-old-'));
    fs.rmdirSync(old);
    fs.renameSync(destination, old);
  }
  let installed = false;
  try {
    fs.renameSync(stage, destination);
    installed = true;
    assertRegular(statePath);
    fs.renameSync(nextState, statePath);
  } catch (error) {
    try {
      if (installed) fs.renameSync(destination, stage);
      if (old) fs.renameSync(old, destination);
    } catch (rollbackError) {
      throw new AggregateError([error, rollbackError], `Build failed and automatic rollback failed; retained output at ${old || stage}`);
    }
    throw error;
  }
  if (old) {
    // Remove only verified generated files, and never follow links.
    for (const name of Object.keys(previous)) {
      const file = path.join(old, ...name.split('/'));
      if (fs.existsSync(file)) fs.unlinkSync(file);
    }
    const removeEmptyDirs = dir => { for (const e of fs.readdirSync(dir, {withFileTypes:true})) if (e.isDirectory() && !e.isSymbolicLink()) removeEmptyDirs(path.join(dir,e.name)); fs.rmdirSync(dir); };
    removeEmptyDirs(old);
  }
  console.log(`Built ${Object.keys(result).length} files into ${destination}`);
} finally {
  // A failed build leaves its staging directory for inspection rather than deleting user files.
}
