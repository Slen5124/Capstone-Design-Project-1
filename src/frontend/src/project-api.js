/* Versioned HTTP client. Tokens live in this instance, never browser storage. */
((root) => {
  class ProjectAPI {
    constructor({baseUrl, token, fetcher = (...args) => globalThis.fetch(...args), cacheTtlMs = 1500, scope = ''}) {
      const url = new URL(baseUrl);
      if (url.username || url.password || url.search || url.hash ||
          !['http:', 'https:'].includes(url.protocol) ||
          (url.protocol === 'http:' && !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname))) {
        throw Error('API 주소는 HTTPS 또는 이 PC의 localhost 주소를 사용하세요.');
      }
      if (url.pathname !== '/' && url.pathname !== '/api/v1' && url.pathname !== '/api/v1/') {
        throw Error('API 서버의 기본 주소를 입력하세요.');
      }
      this.base = url.origin + '/api/v1';
      this.token = token;
      this.fetcher = fetcher;
      this.cacheTtlMs = Number.isFinite(cacheTtlMs) && cacheTtlMs > 0 ? cacheTtlMs : 1500;
      this.cacheScope = String(scope || 'default');
      this._cache = new Map();
      this._pending = new Map();
      this._cacheGeneration = 0;
    }
    invalidate() {
      this._cacheGeneration += 1;
      this._cache.clear();
    }
    _cacheKey(path) { return this.cacheScope + '\u0000' + String(this.token || '') + '\u0000' + this.base + path; }
    async request(path, {method = 'GET', body, raw = false, headers = {}, blob = false, signal, priority} = {}) {
      if (!path.startsWith('/') || path.startsWith('//') || /[\r\n]/.test(path)) throw Error('잘못된 API 경로입니다.');
      method = String(method).toUpperCase();
      const cacheable = method === 'GET' && body === undefined && !raw && !blob && !signal && Object.keys(headers).length === 0;
      const key = cacheable ? this._cacheKey(path) : '';
      if (method !== 'GET') this.invalidate();
      if (cacheable) {
        const now = Date.now(), cached = this._cache.get(key);
        if (cached && cached.generation === this._cacheGeneration && cached.expiresAt > now) return cached.value;
        if (cached) this._cache.delete(key);
        const pending = this._pending.get(key);
        if (pending?.generation === this._cacheGeneration) return pending.promise;
      }
      const generation = this._cacheGeneration;
      const controller = new AbortController();
      const abort = () => controller.abort();
      if (signal?.aborted) abort();
      else signal?.addEventListener('abort', abort, {once: true});
      const timer = setTimeout(() => controller.abort(), 60000);
      const network = (async () => {
        try {
        const response = await this.fetcher(this.base + path, {
          method, signal: controller.signal, cache: 'no-store', credentials: 'omit', redirect: 'error',
          ...(priority ? {priority} : {}),
          headers: {Authorization: 'Bearer ' + this.token, ...(!raw && body ? {'Content-Type': 'application/json'} : {}), ...headers},
          body: body === undefined ? undefined : raw ? body : JSON.stringify(body)
        });
        if (!response.ok) {
          let data;
          try { data = await response.json(); } catch {}
          const message = Array.isArray(data?.detail) ? data.detail.map(e => e.msg).join(' / ') : data?.detail;
          const error = Error(message || 'API 요청을 처리하지 못했습니다. (' + response.status + ')');
          error.status = response.status;
          throw error;
        }
        const value = blob ? await response.blob() : await response.json();
        if (cacheable && generation === this._cacheGeneration) {
          const now = Date.now();
          for (const [oldKey, item] of this._cache) if (item.expiresAt <= now) this._cache.delete(oldKey);
          if (this._cache.size >= 64) this._cache.delete(this._cache.keys().next().value);
          this._cache.set(key, {value, generation, expiresAt: Date.now() + this.cacheTtlMs});
        }
        return value;
        } catch (error) {
          if (error.name === 'AbortError' && !signal?.aborted) throw Error('응답 시간이 초과되었습니다. 입력은 그대로 두고 다시 시도하세요.');
          throw error;
        } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
      })();
      if (cacheable) {
        this._pending.set(key, {generation, promise: network});
        const clearPending = () => {
          if (this._pending.get(key)?.promise === network) this._pending.delete(key);
        };
        network.then(clearPending, clearPending);
      }
      if (method !== 'GET') network.then(() => this.invalidate(), () => this.invalidate());
      return network;
    }
    site(code) { return '/sites/' + encodeURIComponent(code); }
    schedule(code, id) { return this.site(code) + '/schedules/' + encodeURIComponent(id); }
    task(code, schedule, id) { return this.schedule(code, schedule) + '/tasks/' + encodeURIComponent(id); }
    me() { return this.request('/me'); }
    sites() { return this.request('/sites'); }
    createSite(body) { return this.request('/sites', {method:'POST',body}); }
    siteTimezone(latitude,longitude) { return this.request('/site-timezone?'+new URLSearchParams({latitude,longitude})); }
    scheduleImports(code) { return this.request(this.site(code)+'/schedule-imports'); }
    async uploadSchedule(code,file) {
      if(file.size>20*1024*1024||!file.name.toLowerCase().endsWith('.pdf'))throw Error('공정표 PDF는 20MiB 이하로 올려 주세요.');
      const bytes=await file.arrayBuffer(),hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
      return this.request(this.site(code)+'/schedule-imports?filename='+encodeURIComponent(file.name),{method:'POST',raw:true,body:bytes,headers:{'Content-Type':'application/pdf','X-Content-SHA256':hash}});
    }
    schedules(code) { return this.request(this.site(code) + '/schedules'); }
    overview(code) { return this.request(this.site(code) + '/overview'); }
    participants(code) { return this.request(this.site(code) + '/participants'); }
    fieldHome(code, schedule, weekStart = '') {
      return this.request(this.schedule(code, schedule) + '/field-home' + (weekStart ? '?week_start=' + encodeURIComponent(weekStart) : ''));
    }
    dailyRecords(code, filters = {}) {
      const query = new URLSearchParams();
      for (const key of ['schedule_id', 'date_from', 'date_to', 'location_id', 'task_id', 'limit', 'offset', 'include_comparison']) {
        if (filters[key] !== undefined && filters[key] !== null && filters[key] !== '') query.set(key, String(filters[key]));
      }
      return this.request(this.site(code) + '/daily-records?' + query.toString());
    }
    dailyRecord(code, id) { return this.request(this.site(code) + '/daily-records/' + encodeURIComponent(id)); }
    dailyCandidates(code, id, {limit = 50, offset = 0} = {}) {
      const query = new URLSearchParams({limit: String(limit), offset: String(offset)});
      return this.request(this.site(code) + '/daily-records/' + encodeURIComponent(id) + '/candidates?' + query.toString());
    }
    dailyReview(code, id, body) {
      return this.request(this.site(code) + '/daily-records/' + encodeURIComponent(id) + '/reviews', {method: 'POST', body});
    }
    taskDetail(code, schedule, id, weekStart = '') {
      return this.request(this.task(code, schedule, id) + (weekStart ? '?week_start=' + encodeURIComponent(weekStart) : ''));
    }
    tasks(code, schedule, weekStart = '') {
      return this.request(this.schedule(code, schedule) + '/tasks' + (weekStart ? '?week_start=' + encodeURIComponent(weekStart) : ''));
    }
    classify(code, schedule, id, body) { return this.request(this.task(code, schedule, id) + '/classification', {method: 'PATCH', body}); }
    history(code, schedule, id) { return this.request(this.task(code, schedule, id) + '/history'); }
    rejectionRecord(code, schedule, taskId, reviewId) {
      return this.request(this.task(code, schedule, taskId) + '/rejection-records/' + encodeURIComponent(reviewId));
    }
    taskSource(code, schedule, taskId, kind, recordId) {
      return this.request(this.task(code, schedule, taskId) + '/copilot-source/' +
        encodeURIComponent(kind) + '/' + encodeURIComponent(recordId));
    }
    submit(code, schedule, id, body) { return this.request(this.task(code, schedule, id) + '/submissions', {method: 'POST', body}); }
    review(code, schedule, id, body) { return this.request(this.task(code, schedule, id) + '/reviews', {method: 'POST', body}); }
    changeRequests(code, schedule) { return this.request(this.schedule(code, schedule) + '/change-requests'); }
    scheduleProposals(code,schedule,{offset=0}={}) { return this.request(this.schedule(code,schedule)+'/schedule-proposals'+(offset?'?limit=50&offset='+offset:'')); }
    sendScheduleProposal(code,schedule,body) { return this.request(this.schedule(code,schedule)+'/schedule-proposals',{method:'POST',body}); }
    unplannedWork(code,schedule,{limit=100,offset=0}={}) { return this.request(this.schedule(code,schedule)+'/unplanned-work'+(offset||limit!==100?'?'+new URLSearchParams({limit:String(limit),offset:String(offset)}):'')); }
    unplannedWorkCase(code,schedule,id) { return this.request(this.schedule(code,schedule)+'/unplanned-work/'+encodeURIComponent(id)); }
    explainUnplannedWork(code,schedule,id,body) { return this.request(this.schedule(code,schedule)+'/unplanned-work/'+encodeURIComponent(id)+'/explanations',{method:'POST',body}); }
    decideUnplannedWork(code,schedule,id,body) { return this.request(this.schedule(code,schedule)+'/unplanned-work/'+encodeURIComponent(id)+'/decision',{method:'POST',body}); }
    ganttRevisionState(code,schedule) { return this.request(this.schedule(code,schedule)+'/gantt-revisions/state'); }
    ganttRevisions(code,schedule) { return this.request(this.schedule(code,schedule)+'/gantt-revisions'); }
    ganttRevision(code,schedule,id) { return this.request(this.schedule(code,schedule)+'/gantt-revisions/'+encodeURIComponent(id)); }
    previewGanttRevision(code,schedule,body) { return this.request(this.schedule(code,schedule)+'/gantt-revisions/preview',{method:'POST',body}); }
    createGanttRevision(code,schedule,body) { return this.request(this.schedule(code,schedule)+'/gantt-revisions',{method:'POST',body}); }
    applyGanttRevision(code,schedule,id,body) { return this.request(this.schedule(code,schedule)+'/gantt-revisions/'+encodeURIComponent(id)+'/apply',{method:'POST',body}); }
    confirmGanttRevision(code,schedule,id,body) { return this.request(this.schedule(code,schedule)+'/gantt-revisions/'+encodeURIComponent(id)+'/confirmation',{method:'POST',body}); }
    createChange(code, schedule, id, body) { return this.request(this.task(code, schedule, id) + '/change-requests', {method: 'POST', body}); }
    requestDetail(code, schedule, id) { return this.request(this.schedule(code, schedule) + '/change-requests/' + encodeURIComponent(id)); }
    message(code, schedule, id, body) { return this.request(this.schedule(code, schedule) + '/change-requests/' + encodeURIComponent(id) + '/messages', {method: 'POST', body}); }
    decide(code, schedule, id, body) { return this.request(this.schedule(code, schedule) + '/change-requests/' + encodeURIComponent(id) + '/decision', {method: 'POST', body}); }
    applyChange(code,schedule,id,body) { return this.request(this.schedule(code,schedule)+'/change-requests/'+encodeURIComponent(id)+'/apply',{method:'POST',body}); }
    reviseChange(code,schedule,id,body) { return this.request(this.schedule(code,schedule)+'/change-requests/'+encodeURIComponent(id)+'/revisions',{method:'POST',body}); }
    reportInput(code, schedule, week, scheduleBasis = '') { return this.request(this.schedule(code, schedule) + '/report-input?week_start=' + encodeURIComponent(week) + (scheduleBasis ? '&schedule_basis=' + encodeURIComponent(scheduleBasis) : '')); }
    createReport(code, schedule, body) { return this.request(this.schedule(code, schedule) + '/reports', {method: 'POST', body}); }
    reports(code, schedule) { return this.request(this.schedule(code, schedule) + '/reports'); }
    copilotStatus(code, schedule) { return this.request(this.schedule(code, schedule) + '/copilot/status'); }
    sourceMaterial(code) { return this.request(this.site(code) + '/source-material'); }
    sourceAsk(code, body) { return this.request(this.site(code) + '/copilot/ask', {method:'POST', body}); }
    copilotAsk(code, schedule, body) { return this.request(this.schedule(code, schedule) + '/copilot/ask', {method:'POST', body}); }
    copilotHistory(code, schedule, week, before) { const q=new URLSearchParams({week_start:week});if(before)q.set('before',before);return this.request(this.schedule(code,schedule)+'/copilot/history?'+q); }
    sourceHistory(code, before) { return this.request(this.site(code)+'/copilot/history'+(before?'?before='+encodeURIComponent(before):'')); }
    decideReport(code, id, body) { return this.request(this.site(code) + '/reports/' + encodeURIComponent(id) + '/decision', {method: 'POST', body}); }
    async upload(code, file, {id, purpose = 'photo'} = {}) {
      if (file.size <= 0 || file.size > (purpose === 'photo' ? 20 : 10) * 1024 * 1024) {
        throw Error('사진은 20MB, 첨부파일은 10MB 이하의 빈 파일이 아닌 자료를 선택하세요.');
      }
      if (file.name.length > 160) throw Error('파일 이름을 160자 이하로 줄여 주세요.');
      id ||= crypto.randomUUID();
      const bytes = await file.arrayBuffer();
      const checksum = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), n => n.toString(16).padStart(2, '0')).join('');
      const filename = file.name.replace(/[^\p{L}\p{N}_. ()-]/gu, '_');
      const query = new URLSearchParams({file_id: id, filename, purpose});
      return this.request(this.site(code) + '/files?' + query, {method: 'POST', raw: true, body: bytes,
        headers: {'X-Content-SHA256': checksum, 'Content-Type': file.type || 'application/octet-stream'}});
    }
    file(code, id, {preview = false, signal, priority} = {}) {
      return this.request(this.site(code) + '/files/' + encodeURIComponent(id) + (preview ? '?preview=true' : ''), {blob: true, signal, priority});
    }
  }
  if (typeof module !== 'undefined') module.exports = ProjectAPI;
  else root.ProjectAPI = ProjectAPI;
})(typeof window === 'undefined' ? globalThis : window);
