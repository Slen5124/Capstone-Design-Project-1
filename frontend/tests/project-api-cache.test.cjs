const assert = require('node:assert/strict');
const ProjectAPI = require('../src/project-api.js');

const response = value => ({ok: true, json: async () => value});

(async () => {
  let calls = 0;
  const api = new ProjectAPI({
    baseUrl: 'http://127.0.0.1:8001', token: 'test', cacheTtlMs: 20,
    scope: 'hq', fetcher: async url => { calls += 1; return response({url, calls}); }
  });
  const first = await api.me();
  assert.deepEqual(await api.me(), first, 'a short-lived GET should be reused');
  assert.equal(calls, 1);
  await new Promise(resolve => setTimeout(resolve, 30));
  await api.me();
  assert.equal(calls, 2, 'expired entries should fetch again');

  let release;
  const pendingApi = new ProjectAPI({
    baseUrl: 'http://127.0.0.1:8001', token: 'test', scope: 'hq',
    fetcher: async () => { calls += 1; return new Promise(resolve => { release = () => resolve(response({ok: true})); }); }
  });
  const pendingOne = pendingApi.sites(), pendingTwo = pendingApi.sites();
  assert.equal(calls, 3, 'same-key pending GETs should share one network call');
  release();
  await Promise.all([pendingOne, pendingTwo]);
  assert.equal(calls, 3);

  let releaseOld;
  const invalidatingApi = new ProjectAPI({
    baseUrl: 'http://127.0.0.1:8001', token: 'test', scope: 'hq',
    fetcher: async (_url, options) => {
      calls += 1;
      if (options.method === 'POST') return response({saved: true});
      if (calls > 4) return response({fresh: true});
      return new Promise(resolve => { releaseOld = () => resolve(response({old: true})); });
    }
  });
  const old = invalidatingApi.overview('site');
  await invalidatingApi.submit('site', 'schedule', 'task', {id: 'submission'});
  releaseOld();
  await old;
  await invalidatingApi.overview('site');
  assert.equal(calls, 6, 'a mutation must prevent an old in-flight GET from repopulating cache');

  let raceCalls = 0, releaseRaceGet, releaseRacePost;
  const raceApi = new ProjectAPI({
    baseUrl: 'http://127.0.0.1:8001', token: 'test', scope: 'hq',
    fetcher: async (_url, options) => {
      raceCalls += 1;
      if (options.method === 'POST') return new Promise(resolve => { releaseRacePost = () => resolve(response({saved: true})); });
      if (raceCalls === 1) return new Promise(resolve => { releaseRaceGet = () => resolve(response({old: true})); });
      return response({fresh: true});
    }
  });
  const staleRead = raceApi.overview('site');
  const mutation = raceApi.submit('site', 'schedule', 'task', {id: 'submission'});
  releaseRaceGet();
  await staleRead;
  releaseRacePost();
  await mutation;
  await raceApi.overview('site');
  assert.equal(raceCalls, 3, 'mutation completion must invalidate a GET that resolved while it was in flight');

  let scopedCalls = 0;
  const fetchScoped = async () => { scopedCalls += 1; return response({ok: true}); };
  const hq = new ProjectAPI({baseUrl: 'http://127.0.0.1:8001', token: 'test', scope: 'hq', fetcher: fetchScoped});
  const field = new ProjectAPI({baseUrl: 'http://127.0.0.1:8001', token: 'test', scope: 'field', fetcher: fetchScoped});
  await hq.me();
  await field.me();
  hq.token = 'rotated';
  await hq.me();
  assert.equal(scopedCalls, 3, 'role/client and token scopes must not share entries');
  await hq.request('/me', {headers:{AUTHORIZATION:'Bearer custom'}});
  await hq.request('/me', {headers:{AUTHORIZATION:'Bearer custom'}});
  assert.equal(scopedCalls, 5, 'custom header reads bypass cached authorization');
  for (let index=0;index<100;index++) await hq.overview('site-'+index);
  assert.ok(hq._cache.size <= 64, 'long browsing sessions have bounded cache memory');
  console.log('PASS: scoped short GET cache, pending deduplication, TTL and mutation generation invalidation');
})();
