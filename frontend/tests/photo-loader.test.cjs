const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup({idle = true, decode = false} = {}) {
  const observers = [], idles = new Map(), timers = new Map(), calls = [], made = [], revoked = [], events = new Map();
  let sequence = 0;
  class Observer {
    constructor(callback, options) { this.callback = callback; this.options = options; this.targets = new Set(); observers.push(this); }
    observe(img) { this.targets.add(img); }
    unobserve(img) { this.targets.delete(img); }
    disconnect() { this.targets.clear(); }
    show(img, visible = true) { this.callback([{target: img, isIntersecting: visible}]); }
  }
  const decoding = [];
  const sandbox = {
    module: {exports: {}}, AbortController, DOMException, Event, IntersectionObserver: Observer,
    document: {visibilityState: 'visible', addEventListener(name, fn) { events.set(name, fn); }, removeEventListener(name) { events.delete(name); }},
    URL: {createObjectURL(blob) { const url = 'blob:' + blob.name; made.push(url); return url; }, revokeObjectURL(url) { revoked.push(url); }},
    setTimeout(fn) { timers.set(++sequence, fn); return sequence; }, clearTimeout(id) { timers.delete(id); },
    ...(idle ? {requestIdleCallback(fn) { idles.set(++sequence, fn); return sequence; }, cancelIdleCallback(id) { idles.delete(id); }} : {}),
    ...(decode ? {Image: class {decode() {return new Promise((resolve, reject) => decoding.push({resolve, reject}));}}} : {})
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/photo-loader.js'), 'utf8'), sandbox);
  const api = {file(site, id, options) {
    return new Promise((resolve, reject) => { calls.push({site, id, options, resolve: name => resolve({name: name || site + '-' + id}), reject}); });
  }};
  const loader = sandbox.module.exports.create({api});
  return {
    loader, calls, made, revoked, observers, idles, timers, decoding,
    document: sandbox.document, events,
    img() { return {isConnected: true, src: '', errors: 0, dispatchEvent(event) { if (event.type === 'error') this.errors++; }, removeAttribute(name) { if (name === 'src') this.src = ''; }}; },
    visible(img, value = true) { observers.find(observer => !observer.options.rootMargin).show(img, value); },
    near(img, value = true) { observers.find(observer => observer.options.rootMargin).show(img, value); },
    idle() { const pending = [...(idle ? idles : timers).entries()]; (idle ? idles : timers).clear(); pending.forEach(([, fn]) => fn({timeRemaining: () => 20})); }
  };
}
const tick = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };

test('only nearby previews run at idle; visible previews and explicitly opened originals use high priority', async () => {
  const h = setup(), img = h.img();
  h.loader.bind(img, {site: 'brea', id: '1'});
  assert.equal(img.loading, 'lazy');
  assert.equal(img.decoding, 'async');
  assert.equal(img.hidden, false);
  assert.equal(h.calls.length, 0);
  h.near(img);
  assert.equal(h.calls.length, 0);
  h.idle();
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].options.preview, true);
  assert.equal(h.calls[0].options.priority, 'low');
  h.calls[0].resolve();
  await tick();
  assert.equal(img.src, 'blob:brea-1');
  const visible = h.img();
  h.loader.bind(visible, {site: 'brea', id: '2'});
  h.visible(visible);
  assert.equal(h.calls[1].options.preview, true);
  assert.equal(h.calls[1].options.priority, 'high');
  const original = h.loader.url('brea', '1', {original: true});
  assert.equal(h.calls[2].options.preview, false);
  assert.equal(h.calls[2].options.priority, 'high');
  h.calls[2].resolve('full');
  assert.equal(await original, 'blob:full');
  h.loader.dispose();
});

test('deduplicates the same preview and keeps visible work ahead of idle work with two requests maximum', async () => {
  const h = setup();
  const imgs = ['a', 'b', 'c', 'a', 'visible'].map(id => {
    const img = h.img(); h.loader.bind(img, {site: 'brea', id}); return img;
  });
  imgs.slice(0, 4).forEach(img => h.near(img));
  h.idle();
  assert.deepEqual(h.calls.map(call => call.id), ['a', 'b']);
  h.visible(imgs[4]);
  assert.equal(h.calls.length, 2);
  h.calls[0].resolve();
  await tick();
  assert.deepEqual(h.calls.map(call => call.id), ['a', 'b', 'visible']);
  assert.equal(imgs[0].src, 'blob:brea-a');
  assert.equal(imgs[3].src, 'blob:brea-a');
  h.idle();
  assert.equal(h.calls.length, 3);
  h.calls[1].resolve();
  await tick();
  h.idle();
  assert.deepEqual(h.calls.map(call => call.id), ['a', 'b', 'visible', 'c']);
  h.loader.dispose();
});

test('reset aborts old work and ignores obsolete scopes while retaining ready previews for navigation', async () => {
  const h = setup(), img = h.img();
  h.loader.reset('old');
  h.loader.bind(img, {site: 'brea', id: 'old', scope: 'old'});
  h.visible(img);
  const original = h.loader.url('brea', 'detail', {original: true});
  const rejected = assert.rejects(original, {name: 'AbortError'});
  h.loader.reset('new');
  await rejected;
  assert.equal(h.calls[0].options.signal.aborted, true);
  assert.equal(h.calls[1].options.signal.aborted, true);
  assert.ok(h.observers.every(observer => observer.targets.size === 0));
  h.calls.forEach(call => call.resolve());
  await tick();
  assert.equal(img.src, '');
  assert.deepEqual(h.made, []);
  h.loader.bind(h.img(), {site: 'brea', id: 'stale', scope: 'old'});
  assert.equal(h.calls.length, 2);
  const fresh = h.img();
  h.loader.bind(fresh, {site: 'vegas', id: 'new', scope: 'new'});
  h.observers.at(-2).show(fresh);
  assert.equal(h.calls[2].site, 'vegas');
  h.calls[2].resolve();
  await tick();
  assert.equal(fresh.src, 'blob:vegas-new');
  h.loader.reset('later');
  assert.equal(h.revoked.includes('blob:vegas-new'), false);
  const revisited = h.img();
  h.loader.bind(revisited, {site: 'vegas', id: 'new', scope: 'later'});
  await tick();
  assert.equal(revisited.src, 'blob:vegas-new', 'ready previews attach without waiting for an observer');
  assert.equal(h.calls.length, 3, 'navigation does not download the same preview again');
  h.loader.dispose();
  assert.ok(h.revoked.includes('blob:vegas-new'));
});

test('rebinding or detaching an image prevents stale updates and a failed preview can retry on rebind', async () => {
  const h = setup(), img = h.img();
  h.loader.bind(img, {site: 'brea', id: 'first'}); h.visible(img);
  h.loader.bind(img, {site: 'brea', id: 'second'}); h.visible(img);
  h.calls[0].resolve();
  await tick();
  assert.equal(img.src, '');
  h.calls[1].reject(new Error('temporary'));
  await tick();
  assert.equal(img.errors, 1);
  h.loader.bind(img, {site: 'brea', id: 'second'}); h.visible(img);
  assert.equal(h.calls.length, 3);
  img.isConnected = false;
  h.calls[2].resolve();
  await tick();
  assert.equal(img.src, '');
  h.loader.dispose();
});

test('idle queue drops previews that moved away and visible promotion cancels an unnecessary idle callback', async () => {
  const h = setup(), far = h.img(), visible = h.img();
  h.loader.bind(far, {site: 'brea', id: 'far'}); h.near(far); h.near(far, false);
  h.idle();
  assert.equal(h.calls.length, 0);
  h.loader.bind(visible, {site: 'brea', id: 'visible'}); h.near(visible);
  assert.equal(h.idles.size, 1);
  h.visible(visible);
  assert.equal(h.calls[0].id, 'visible');
  assert.equal(h.calls[0].options.priority, 'high');
  assert.equal(h.idles.size, 0);
  h.loader.dispose();
  await tick();
});

test('hidden documents pause nearby previews and resume them on visibilitychange', () => {
  const h = setup(), img = h.img();
  h.loader.bind(img, {site: 'brea', id: '1'}); h.near(img);
  h.document.visibilityState = 'hidden';
  h.idle();
  assert.equal(h.calls.length, 0);
  assert.equal(h.idles.size, 0);
  h.document.visibilityState = 'visible';
  h.events.get('visibilitychange')();
  h.idle();
  assert.equal(h.calls.length, 1);
  h.loader.dispose();
  assert.equal(h.events.size, 0);
});

test('visible pictures stay pinned; offscreen eviction clears src before a later visible refetch', async () => {
  const h = setup(), img = h.img();
  h.loader.bind(img, {site: 'brea', id: 'pinned'}); h.visible(img);
  h.calls[0].resolve();
  await tick();
  for (let i = 0; i < 40; i++) {
    const other = h.img(); h.loader.bind(other, {site: 'brea', id: String(i)}); h.near(other); h.idle();
    h.calls.at(-1).resolve(); await tick();
  }
  assert.equal(img.src, 'blob:brea-pinned');
  assert.equal(h.revoked.includes('blob:brea-pinned'), false);
  h.visible(img, false);
  const other = h.img(); h.loader.bind(other, {site: 'brea', id: 'next'}); h.near(other); h.idle();
  h.calls.at(-1).resolve(); await tick();
  assert.equal(img.src, '');
  assert.ok(h.revoked.includes('blob:brea-pinned'));
  h.visible(img);
  assert.equal(h.calls.at(-1).id, 'pinned');
  h.loader.dispose();
});

test('site and preview variant have independent entries; ready preview reuse makes no duplicate fetch', async () => {
  const h = setup();
  const one = h.loader.url('brea', 'same');
  const again = h.loader.url('brea', 'same');
  const otherSite = h.loader.url('vegas', 'same');
  assert.equal(h.calls.length, 2);
  assert.equal(h.calls[0].options.preview, true);
  h.calls[0].resolve(); h.calls[1].resolve();
  assert.deepEqual(await Promise.all([one, again, otherSite]), ['blob:brea-same', 'blob:brea-same', 'blob:vegas-same']);
  assert.equal(await h.loader.url('brea', 'same'), 'blob:brea-same');
  assert.equal(h.calls.length, 2);
  h.loader.dispose();
});

test('caps unpinned ready URL cache and revokes all retained URLs on dispose', async () => {
  const h = setup();
  for (let i = 0; i < 40; i++) {
    const img = h.img(); h.loader.bind(img, {site: 'brea', id: String(i)}); h.near(img); h.idle();
    h.calls.at(-1).resolve();
    await tick();
  }
  assert.equal(h.made.length - h.revoked.length, 32);
  h.loader.dispose();
  assert.equal(h.made.length - h.revoked.length, 0);
  await assert.rejects(h.loader.url('brea', 'later'), {name: 'AbortError'});
});

test('explicit URLs remain valid until scope reset even when many visible previews pin the cache', async () => {
  const h = setup();
  for (let i = 0; i < 32; i++) {
    const img = h.img(); h.loader.bind(img, {site: 'brea', id: String(i)}); h.visible(img);
    h.calls.at(-1).resolve(); await tick();
  }
  const original = h.loader.url('brea', 'detail', {original: true});
  h.calls.at(-1).resolve('detail');
  assert.equal(await original, 'blob:detail');
  assert.equal(h.revoked.includes('blob:detail'), false);
  h.loader.reset('next');
  assert.ok(h.revoked.includes('blob:detail'));
  h.loader.dispose();
});

test('idle fallback is delayed and reset cancels it before any nearby request', async () => {
  const h = setup({idle: false}), img = h.img();
  h.loader.bind(img, {site: 'brea', id: '1'}); h.near(img);
  assert.equal(h.calls.length, 0);
  assert.equal(h.timers.size, 1);
  h.loader.reset('new');
  assert.equal(h.timers.size, 0);
  h.idle();
  assert.equal(h.calls.length, 0);
  const fresh = h.img();
  h.loader.bind(fresh, {site: 'brea', id: '2'});
  h.observers.at(-1).show(fresh);
  h.idle();
  assert.equal(h.calls[0].options.priority, 'low');
  h.loader.dispose();
});

test('warms the next task photos gradually, deduplicates them and pauses background downloads when hidden', async () => {
  const h = setup();
  h.loader.warm('brea', ['a', 'b', 'a', 'c']);
  assert.equal(h.calls.length, 0);
  h.idle();
  assert.deepEqual(h.calls.map(call => call.id), ['a', 'b']);
  assert.ok(h.calls.every(call => call.options.preview && call.options.priority === 'low'));
  const img = h.img();
  h.loader.bind(img, {site: 'brea', id: 'a'}); h.visible(img);
  h.calls[0].resolve(); h.calls[1].resolve(); await tick();
  assert.equal(img.src, 'blob:brea-a');
  h.document.visibilityState = 'hidden'; h.idle();
  assert.equal(h.calls.length, 2);
  h.document.visibilityState = 'visible'; h.events.get('visibilitychange')(); h.idle();
  assert.deepEqual(h.calls.map(call => call.id), ['a', 'b', 'c']);
  h.loader.reset('next');
  assert.equal(h.calls[2].options.signal.aborted, true);
  h.loader.dispose();
});

test('previews decode before display and a context change during decoding cannot paint the previous photo', async () => {
  const h = setup({decode: true}), img = h.img();
  h.loader.bind(img, {site: 'brea', id: 'one'}); h.visible(img);
  h.calls[0].resolve(); await tick();
  assert.equal(img.src, '', 'a downloaded but undecoded image is not swapped into the screen');
  h.decoding[0].resolve(); await tick();
  assert.equal(img.src, 'blob:brea-one');
  const next = h.img(); h.loader.bind(next, {site: 'brea', id: 'two'}); h.visible(next);
  h.calls[1].resolve(); await tick();
  h.loader.reset('new-site');
  assert.ok(h.revoked.includes('blob:brea-two'));
  h.decoding[1].resolve(); await tick();
  assert.equal(next.src, '');
  h.loader.dispose();
});
