const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../src/photo-loader.js'), 'utf8');
function setup() {
  const stores = new Map();
  const caches = {
    async keys() { return [...stores.keys()]; },
    async delete(key) { return stores.delete(key); },
    async open(name) {
      if (!stores.has(name)) stores.set(name, new Map());
      const map = stores.get(name);
      return {
        async match(key) { return map.get(String(key))?.clone(); },
        async delete(key) { return map.delete(String(key)); },
        async put(key, response) { map.set(String(key), response.clone()); },
        async keys() { return [...map.keys()]; }
      };
    }
  };
  const sandbox = {module: {exports: {}}, caches, Response, location: {origin: 'https://test.example'}};
  vm.runInNewContext(source, sandbox);
  const api = {previewCacheNamespace: 'a'.repeat(64), cacheScope: 'hq'};
  return {create: sandbox.module.exports.previewStore, api, caches, stores};
}
test('small previews survive a page change only within the current authenticated session and role', async () => {
  const h = setup(), one = h.create(h.api);
  await one.put('brea', 'p1', new Blob(['small'], {type: 'image/jpeg'}));
  assert.equal(await (await h.create(h.api).get('brea', 'p1')).text(), 'small');
  assert.equal(await h.create({...h.api, cacheScope: 'field'}).get('brea', 'p1'), null);
  assert.equal(await one.get('vegas', 'p1'), null);
  const next = h.create({...h.api, previewCacheNamespace: 'b'.repeat(64)});
  assert.equal(await next.get('brea', 'p1'), null);
  assert.equal([...h.stores.keys()].some(name => name.includes('a'.repeat(64))), false);
});
test('expired, oversized and non-image data cannot be reused; storage failure never blocks network fallback', async () => {
  const h = setup(), cache = h.create(h.api);
  await cache.put('brea', 'large', new Blob([new Uint8Array(128 * 1024 + 1)], {type: 'image/jpeg'}));
  await cache.put('brea', 'json', new Blob(['{}'], {type: 'application/json'}));
  assert.equal(await cache.get('brea', 'large'), null);
  assert.equal(await cache.get('brea', 'json'), null);
  await cache.put('brea', 'old', new Blob(['small'], {type: 'image/jpeg'}));
  const map = [...h.stores.values()][0], key = [...map.keys()][0];
  map.set(key, new Response('expired', {headers: {'content-type': 'image/jpeg', 'x-alo-saved-at': '1'}}));
  assert.equal(await cache.get('brea', 'old'), null);
  const broken = setup(); broken.caches.open = async () => { throw Error('quota'); };
  assert.equal(await broken.create(broken.api).get('brea', 'one'), null);
  const unscoped = h.create({...h.api, previewCacheNamespace: ''});
  await unscoped.put('brea', 'private', new Blob(['small'], {type: 'image/jpeg'}));
  assert.equal(await unscoped.get('brea', 'private'), null);
});
test('the disk cache retains at most 96 small previews', async () => {
  const h = setup(), cache = h.create(h.api);
  for (let i = 0; i < 99; i++) await cache.put('brea', String(i), new Blob(['small'], {type: 'image/jpeg'}));
  assert.equal([...h.stores.values()][0].size, 96);
  assert.equal(await cache.get('brea', '0'), null);
  assert.equal(await (await cache.get('brea', '98')).text(), 'small');
});
