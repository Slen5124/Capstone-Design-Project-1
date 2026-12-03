/* Authenticated previews stay small; originals are fetched only by an explicit url() call. */
((root) => {
  // Only small previews are retained, under a digest unique to the authenticated
  // session. Neither originals nor credentials are written to browser storage.
  function previewStore(api) {
    const prefix = 'alo-preview-v1-', ttl = 15 * 60 * 1000;
    const enabled = !!(root.caches && root.Response && root.location?.origin && /^[a-f0-9]{64}$/.test(api.previewCacheNamespace || ''));
    let opened, writes = Promise.resolve();
    const key = (site, id) => root.location.origin + '/__alo_preview__/' + [api.cacheScope || 'default', site, id].map(encodeURIComponent).join('/');
    function open() {
      return opened ||= (async () => {
        const name = prefix + api.previewCacheNamespace;
        const names = await root.caches.keys();
        await Promise.all(names.filter(n => n.startsWith(prefix) && n !== name).map(n => root.caches.delete(n)));
        return root.caches.open(name);
      })().catch(() => null);
    }
    return {enabled, async get(site, id) {
      if (!enabled) return null;
      try {
        const cache = await open(), response = await cache?.match(key(site, id));
        if (!response) return null;
        const saved = Number(response.headers.get('x-alo-saved-at'));
        if (!saved || Date.now() - saved > ttl || saved > Date.now() || !response.headers.get('content-type')?.startsWith('image/')) {
          await cache.delete(key(site, id)); return null;
        }
        return await response.blob();
      } catch { return null; }
    }, put(site, id, blob) {
      if (!enabled || !blob.type?.startsWith('image/') || blob.size > 128 * 1024) return Promise.resolve();
      // At most 96 * 128 KiB = 12 MiB per session. Serial writes keep the cap exact.
      writes = writes.then(async () => {
        const cache = await open(); if (!cache) return;
        const url = key(site, id);
        await cache.delete(url);
        await cache.put(url, new root.Response(blob, {headers: {'Content-Type': blob.type, 'X-Alo-Saved-At': String(Date.now())}}));
        const keys = await cache.keys();
        await Promise.all(keys.slice(0, Math.max(0, keys.length - 96)).map(k => cache.delete(k)));
      }).catch(() => {});
      return writes;
    }};
  }

  function create({api}) {
    const entries = new Map(), bindings = new Map();
    const store = previewStore(api);
    let generation = 0, scope, disposed = false, active = 0, idleHandle = null;
    let visibleObserver, nearbyObserver, high = [], low = [];
    const idle = root.requestIdleCallback ? fn => root.requestIdleCallback(fn, {timeout: 1000}) : fn => root.setTimeout(fn, 80);
    const cancelIdle = root.cancelIdleCallback ? id => root.cancelIdleCallback(id) : id => root.clearTimeout(id);
    const aborted = () => new DOMException('Photo view changed', 'AbortError');
    const live = binding => !disposed && binding.generation === generation && bindings.get(binding.img) === binding && binding.img.isConnected !== false;

    function cancel(entry) {
      entry.state = 'cancelled';
      entry.controller.abort();
      if (entry.url) root.URL.revokeObjectURL(entry.url);
      entry.reject(aborted());
      if (entries.get(entry.key) === entry) entries.delete(entry.key);
    }

    function sweep() {
      [...bindings.values()].forEach(binding => { if (!live(binding)) unbind(binding); });
    }

    function trim() {
      sweep();
      let ready = [...entries.values()].filter(entry => entry.state === 'ready' && !entry.explicit);
      for (const entry of ready) {
        if (ready.length <= 32) break;
        // Keep displayed pictures pinned; offscreen previews can be fetched again when needed.
        if ([...entry.bindings].some(binding => live(binding) && binding.visible)) continue;
        entries.delete(entry.key);
        entry.bindings.forEach(binding => {
          if (binding.entry === entry) {
            binding.img.removeAttribute('src');
            binding.entry = null;
          }
        });
        entry.bindings.clear();
        root.URL.revokeObjectURL(entry.url);
        ready = ready.filter(item => item !== entry);
      }
    }

    function scheduleIdle() {
      if (disposed || root.document?.visibilityState === 'hidden' || !low.some(entry => entry.state === 'queued' && entry.priority === 'low')) {
        if (idleHandle !== null) cancelIdle(idleHandle);
        idleHandle = null;
        return;
      }
      if (idleHandle !== null) return;
      idleHandle = idle(() => {
        idleHandle = null;
        if (root.document?.visibilityState !== 'hidden') pump(true);
      });
    }

    function next(queue, priority) {
      while (queue.length) {
        const entry = queue.shift();
        if (entry.generation !== generation || entry.state !== 'queued' || entry.priority !== priority) continue;
        if (!entry.explicit && !entry.warm && ![...entry.bindings].some(binding => live(binding) && (binding.visible || binding.near))) {
          cancel(entry);
          continue;
        }
        return entry;
      }
    }

    function pump(allowLow = false) {
      while (!disposed && active < 2) {
        const entry = next(high, 'high') || (allowLow && next(low, 'low'));
        if (!entry) break;
        start(entry);
      }
    }

    async function start(entry) {
      entry.state = 'loading';
      active++;
      try {
        let blob = !entry.original && store.enabled ? await store.get(entry.site, entry.id) : null;
        if (entry.generation !== generation || entry.state === 'cancelled' || disposed) return;
        if (!blob) {
          blob = await api.file(entry.site, entry.id, {preview: !entry.original, signal: entry.controller.signal, priority: entry.priority});
          if (entry.generation !== generation || entry.state === 'cancelled' || disposed) return;
          if (!entry.original) store.put(entry.site, entry.id, blob);
        }
        if (entry.generation !== generation || entry.state === 'cancelled' || disposed) return;
        entry.url = root.URL.createObjectURL(blob);
        if (!entry.original && root.Image) {
          entry.decoded = new root.Image();
          entry.decoded.decoding = 'async'; entry.decoded.src = entry.url;
          if (entry.decoded.decode) await entry.decoded.decode();
        }
        if (entry.generation !== generation || entry.state === 'cancelled' || disposed) return;
        entry.state = 'ready';
        entry.resolve(entry.url);
        trim();
      } catch (error) {
        if (entry.state !== 'cancelled') {
          entry.state = 'failed';
          if (entry.url) root.URL.revokeObjectURL(entry.url);
          if (entries.get(entry.key) === entry) entries.delete(entry.key);
          entry.reject(error);
        }
      } finally {
        if (entry.generation === generation) {
          active--;
          pump();
          scheduleIdle();
        }
      }
    }

    function request(site, id, original, priority, explicit = false, warm = false) {
      const key = JSON.stringify([site, id, original]);
      let entry = entries.get(key);
      if (!entry) {
        entry = {key, site, id, original, priority, generation, state: 'queued', explicit, warm,
          controller: new AbortController(), bindings: new Set()};
        entry.promise = new Promise((resolve, reject) => { entry.resolve = resolve; entry.reject = reject; });
        entries.set(key, entry);
        (priority === 'high' ? high : low).push(entry);
      } else {
        entry.explicit ||= explicit;
        entry.warm ||= warm;
        if (entry.state === 'ready') { entries.delete(key); entries.set(key, entry); }
        if (priority === 'high' && entry.priority === 'low' && entry.state === 'queued') {
          entry.priority = 'high';
          high.push(entry);
        }
      }
      return entry;
    }

    function load(binding, priority) {
      if (!live(binding)) return;
      const entry = request(binding.site, binding.id, false, priority);
      if (binding.entry !== entry) {
        binding.entry = entry;
        entry.bindings.add(binding);
        entry.promise.then(url => {
          if (live(binding) && binding.entry === entry) binding.img.src = url;
        }).catch(error => {
          if (error.name !== 'AbortError' && live(binding) && binding.entry === entry && root.Event) {
            binding.img.dispatchEvent?.(new root.Event('error'));
          }
        });
      }
      binding.img.fetchPriority = priority;
      if (priority === 'high') pump();
      scheduleIdle();
    }

    function ensureObservers() {
      if (visibleObserver || !root.IntersectionObserver) return;
      const epoch = generation;
      visibleObserver = new root.IntersectionObserver(changes => {
        if (epoch !== generation) return;
        changes.forEach(change => {
          const binding = bindings.get(change.target);
          if (!binding) return;
          binding.visible = change.isIntersecting;
          if (binding.visible) load(binding, 'high');
        });
        trim();
      }, {threshold: 0});
      nearbyObserver = new root.IntersectionObserver(changes => {
        if (epoch !== generation) return;
        changes.forEach(change => {
          const binding = bindings.get(change.target);
          if (!binding) return;
          binding.near = change.isIntersecting;
          if (binding.near) load(binding, binding.visible ? 'high' : 'low');
        });
      }, {rootMargin: '600px 0px', threshold: 0});
    }

    function unbind(binding) {
      if (bindings.get(binding.img) !== binding) return;
      bindings.delete(binding.img);
      visibleObserver?.unobserve(binding.img);
      nearbyObserver?.unobserve(binding.img);
      binding.img.removeAttribute('src');
      const entry = binding.entry;
      if (!entry) return;
      entry.bindings.delete(binding);
      if (!entry.explicit && !entry.warm && !entry.bindings.size && ['queued', 'loading'].includes(entry.state)) {
        cancel(entry);
      }
    }

    function bind(img, {site, id, scope: bindingScope = scope}) {
      if (disposed || bindingScope !== scope) return () => {};
      sweep();
      if (bindings.has(img)) unbind(bindings.get(img));
      img.loading = 'lazy';
      img.decoding = 'async';
      img.hidden = false;
      const binding = {img, site, id, generation, visible: false, near: false, entry: null};
      bindings.set(img, binding);
      if (entries.get(JSON.stringify([site, id, false]))?.state === 'ready') load(binding, 'high');
      ensureObservers();
      if (visibleObserver) {
        visibleObserver.observe(img);
        nearbyObserver.observe(img);
      } else {
        // Older browsers still request previews only, gradually and with bounded concurrency.
        binding.near = true;
        load(binding, 'low');
      }
      return () => unbind(binding);
    }

    function url(site, id, {original = false} = {}) {
      if (disposed) return Promise.reject(aborted());
      const entry = request(site, id, original, 'high', true);
      pump();
      scheduleIdle();
      return entry.promise;
    }

    function warm(site, ids) {
      if (disposed) return;
      for (const id of [...new Set(ids.filter(Boolean))].slice(0, 16)) {
        const entry = request(site, id, false, 'low', false, true);
        entry.promise.catch(() => {});
      }
      scheduleIdle();
    }

    function reset(nextScope, retain = true) {
      generation++;
      scope = nextScope;
      if (idleHandle !== null) cancelIdle(idleHandle);
      idleHandle = null;
      visibleObserver?.disconnect();
      nearbyObserver?.disconnect();
      visibleObserver = nearbyObserver = null;
      bindings.forEach(binding => binding.img.removeAttribute('src'));
      bindings.clear();
      entries.forEach(entry => {
        entry.bindings.clear();
        if (retain && entry.state === 'ready' && !entry.original) {
          entry.generation = generation; entry.explicit = false; entry.warm = false;
          return;
        }
        if (entry.url) root.URL.revokeObjectURL(entry.url);
        if (entry.state !== 'ready') {
          entry.state = 'cancelled';
          entry.controller.abort();
          entry.reject(aborted());
        }
        entries.delete(entry.key);
      });
      high = []; low = []; active = 0;
      trim();
    }

    const resume = () => { if (root.document?.visibilityState !== 'hidden') scheduleIdle(); };
    root.document?.addEventListener('visibilitychange', resume);
    return {bind, url, warm, reset, dispose() {
      reset(undefined, false);
      disposed = true;
      root.document?.removeEventListener('visibilitychange', resume);
    }};
  }
  if (typeof module !== 'undefined') module.exports = {create, previewStore};
  else root.ProjectPhotoLoader = {create};
})(typeof window === 'undefined' ? globalThis : window);

;
/* Same-origin test connection; AWS credentials remain on the server. */
window.AWSConnection = {
  async open(role='hq') {
    let session;
    const bootstrap=globalThis.document?.getElementById('aloha-session-bootstrap');
    if(bootstrap){
      bootstrap.remove();
      try{
        const snapshot=JSON.parse(bootstrap.textContent),value=snapshot.session,age=Date.now()-snapshot.issued_at;
        if(Number.isFinite(snapshot.issued_at)&&age>=-1000&&age<=15000&&['hq','field'].includes(value?.role)&&(role==null||value.role===role)&&value.status==='approved'&&!value.needs_relogin&&typeof value.csrf==='string'&&value.csrf.length>=16&&typeof value.site_code==='string'&&typeof value.schedule_id==='string')session=value;
      }catch{ /* Older or malformed HTML retains the authenticated endpoint fallback. */ }
    }
    if(!session){
      const response=await fetch('/session',{cache:'no-store',credentials:'same-origin'});
      if(!response.ok)throw Error('AWS 시험 연결을 열 수 없습니다. 연결 실행기를 다시 실행하세요.');
      session=await response.json();
    }
    role=role??session.role;
    if(!['hq','field'].includes(role))throw Error('로그인한 계정의 역할을 확인하세요.');
    window.AWSConnection.role=session.role;
    const api=new ProjectAPI({baseUrl:location.origin,token:'',fetcher:(url,options={})=>{
      const target=new URL(url);if(target.origin!==location.origin)throw Error('다른 서버로 요청할 수 없습니다.');
      const headers={...options.headers,'X-CSRF-Token':session.csrf};delete headers.Authorization;
      return fetch('/gateway/'+role+target.pathname+target.search,{...options,headers,credentials:'same-origin'});
    },scope:role,cacheTtlMs:15000});
    if (session.csrf && globalThis.crypto?.subtle) {
      try {
        const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(session.csrf));
        api.previewCacheNamespace=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('');
      } catch { /* Memory previews still work if browser storage/crypto is unavailable. */ }
    }
    return {api,session};
  },
  weekStart(week){return new Date(Date.UTC(2025,0,6)+(week-1)*604800000).toISOString().slice(0,10);},
  week(){const n=Number(new URLSearchParams(location.search).get('week'))||7;return n>=1&&n<=15&&Number.isInteger(n)?n:7;}
};
