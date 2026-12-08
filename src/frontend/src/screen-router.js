/* Same-document navigation for the existing HQ screens; never executes fetched scripts. */
((root) => {
  const names = new Set(['index.html', '00-site-overview.html', '01-hq-review.html', '03-weekly-report.html']);
  function route(value, base) {
    const url = new URL(value, base);
    if (url.origin !== new URL(base).origin || !url.pathname.startsWith('/fe/')) return null;
    const name = url.pathname.slice(4);
    if (!names.has(name) || url.searchParams.has('add')) return null;
    return url;
  }
  function identity(s) {
    if (!s || s.status !== 'approved' || s.needs_relogin || s.role !== 'hq' || !s.username || !s.csrf) return '';
    return JSON.stringify([s.username, s.role, s.csrf, s.site_code, s.schedule_id, !!s.can_approve]);
  }
  function key(url) {
    const next = new URL(url); next.hash = ''; next.searchParams.delete('view'); next.searchParams.sort();
    return next.pathname + next.search;
  }
  function placeholder(page) {
    const shell=root.document.createElement('div');shell.id='route-placeholder';shell.className='screen-route-skeleton screen-route-'+page;shell.setAttribute('aria-hidden','true');
    shell.innerHTML='<div class="screen-route-list">'+Array.from({length:5},()=>'<div class="screen-route-row"><i></i><span></span></div>').join('')+'</div><div class="screen-route-content"><div class="screen-route-line"></div><div class="screen-route-media"></div><div class="screen-route-line short"></div><div class="screen-route-line"></div></div>';
    return shell;
  }
  function create(options) {
    const {document, location, history} = root;
    const templates = new Map(), views = new Map();
    let currentIdentity = identity(options.session), serial = 0, stopped = false, prefetchTimer, activating = false, queued = null;
    const fetcher = options.fetcher || ((...args) => root.fetch(...args));
    const clear = () => { views.clear(); templates.clear(); options.api?.invalidate(); };
    const before = changed => root.dispatchEvent(new root.CustomEvent('aloha:route-before', {cancelable:true, detail:{identityChanged:changed}}));
    async function template(url, priority = 'auto') {
      if (templates.has(url.pathname)) return templates.get(url.pathname);
      const pending = (async () => {
        const response = await fetcher(url.href, {credentials:'same-origin', cache:'no-store', priority});
        if (!response.ok || new URL(response.url || url.href).pathname !== url.pathname) throw Error('화면 주소를 확인할 수 없습니다.');
        const parsed = new root.DOMParser().parseFromString(await response.text(), 'text/html');
        const work = parsed.querySelector('.work');
        if (!work || !parsed.body.classList.contains('aws-native')) throw Error('지원하지 않는 화면입니다.');
        work.querySelectorAll('script,#site-chat,[data-site-chat-tab]:not([data-site-chat-shell])').forEach(el => el.remove());
        return {html:work.innerHTML, inline:parsed.head.querySelector('style')?.textContent || '', styles:[...parsed.querySelectorAll('link[rel="stylesheet"][href]')].map(el=>el.getAttribute('href'))};
      })();
      templates.set(url.pathname, pending);
      try { return await pending; } catch (error) { templates.delete(url.pathname); throw error; }
    }
    function remember() {
      const snapshot = options.capture(); if (!snapshot) return;
      const id = key(options.currentURL()); views.delete(id);
      views.set(id, {snapshot, saved:Date.now(), version:options.api?._cacheGeneration});
      while (views.size > 6) views.delete(views.keys().next().value);
    }
    async function navigate(value, {pop = false} = {}) {
      const url = route(value, location.href);
      if (stopped || !url) return false;
      if (activating) { queued = {value, pop}; return true; }
      if (key(url) === key(location.href) && !pop) {
        if (url.searchParams.get('view') !== new URL(location.href).searchParams.get('view')) {
          history.pushState(null,'',url.pathname+url.search+url.hash);
          root.dispatchEvent(new root.PopStateEvent('popstate'));
        }
        return true;
      }
      if (!options.canLeave()) { if (pop) history.replaceState(null, '', options.currentURL()); return true; }
      const turn = ++serial;
      let ownsActivation = false;
      document.body.dataset.routeLoading = 'true';
      try {
        const next = await template(url);
        if (turn !== serial || stopped) return true;
        // This request is deliberately fresh; a cached screen never grants access.
        const response = await fetcher('/session', {credentials:'same-origin', cache:'no-store'});
        if (!response.ok) throw Object.assign(Error('로그인 상태를 다시 확인해 주세요.'), {auth:true});
        const session = await response.json(), nextIdentity = identity(session);
        if (!nextIdentity || nextIdentity !== currentIdentity) throw Object.assign(Error('로그인 계정이 변경되었습니다.'), {auth:true});
        if (turn !== serial || stopped) return true;
        if (!options.canLeave() || !before(false)) {
          if (pop) history.replaceState(null, '', options.currentURL());
          return true;
        }
        remember();
        const cached = views.get(key(url));
        const usable = cached && Date.now() - cached.saved < 15000 && cached.version === options.api?._cacheGeneration;
        if (!pop) history.pushState(null, '', url.pathname + url.search + url.hash);
        else history.replaceState(null, '', url.pathname + url.search + url.hash);
        activating = true; ownsActivation = true;
        await options.activate({url, template:next, session, snapshot:usable ? cached.snapshot : null});
        if (turn === serial) { options.onReady?.(); prefetch(); }
        return true;
      } catch (error) {
        if (turn !== serial || stopped) return true;
        if (error.auth) {
          clear(); before(true); options.destroy?.();
          document.querySelector('.work')?.replaceChildren();
          document.querySelectorAll('#chat-widget,#chat-launcher').forEach(el=>{el.hidden=true});
          location.assign('/login');
        } else {
          options.onError?.(error); location.assign(url.href);
        }
        return true;
      } finally {
        if (ownsActivation) activating = false;
        if (turn === serial) delete document.body.dataset.routeLoading;
        if (!activating && queued && !stopped) { const next=queued;queued=null;navigate(next.value,{pop:next.pop}); }
      }
    }
    function prefetch() {
      root.clearTimeout(prefetchTimer);
      if (stopped || document.hidden || root.navigator?.connection?.saveData || /(^|-)2g$/.test(root.navigator?.connection?.effectiveType || '')) return;
      prefetchTimer = root.setTimeout(async () => {
        const paths = new Set();
        for (const a of document.querySelectorAll('.tabs a[href],#home-menu[href],#open-site[href]')) {
          const url = route(a.href, location.href);
          if (!url || paths.has(url.pathname) || url.pathname === location.pathname) continue;
          paths.add(url.pathname);
          try { await template(url, 'low'); } catch { /* Normal navigation remains available. */ }
          if (stopped || document.hidden || paths.size >= 3) break;
        }
        if (!stopped) options.prefetchData?.();
      }, 700);
    }
    const click = event => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const a = event.target.closest?.('a[href]');
      if (!a || a.download || a.target && a.target !== '_self' || !route(a.href, location.href)) return;
      // In-page anchors and chat view toggles belong to the existing screen.
      if (key(a.href) === key(location.href) && (new URL(a.href).hash || new URL(a.href).searchParams.has('view'))) return;
      event.preventDefault(); navigate(a.href);
    };
    const pop = () => { if (key(location.href) !== key(options.currentURL())) navigate(location.href, {pop:true}); };
    document.addEventListener('click', click);
    root.addEventListener('popstate', pop);
    return {navigate, prefetch, clear, destroy() {
      stopped=true; serial++; root.clearTimeout(prefetchTimer); clear();
      document.removeEventListener('click',click); root.removeEventListener('popstate',pop);
    }};
  }
  const api = {route, identity, key, create, placeholder};
  if (typeof module !== 'undefined') module.exports = api;
  else {
    root.AlohaScreenRouter = api;
    const work=root.document.querySelector('.aws-native[data-loading] .work');
    if(work){
      const path=root.location.pathname,page=path.includes('00-site')?'gantt':path.includes('01-hq')?'review':path.includes('03-weekly')?'report':'home';
      const title={home:'매장 공사 현황',gantt:'간트 일정',review:'작업별 검토',report:'주간 보고서'};
      const heading=work.querySelector('.heading h1'),description=work.querySelector('.heading p');if(heading)heading.textContent=title[page];if(description)description.textContent='';
      work.dataset.routePending='true';work.setAttribute('aria-busy','true');(work.querySelector('.tabs')||work.querySelector('.heading')).after(placeholder(page));
    }
  }
})(typeof window === 'undefined' ? globalThis : window);
