/* Explicit opt-in: demo data and live UUIDs never share storage or submissions. */
const FieldAPI = (() => {
  const date = value => {
    const text = String(value ?? '');
    const parsed = new Date(/^\d{4}-\d{2}-\d{2}$/.test(text) ? text + 'T00:00:00Z' : text);
    if (!Number.isFinite(+parsed)) throw Error('공정표 날짜를 확인하세요.');
    return parsed;
  };
  const monday = value => {
    const parsed = date(value);
    parsed.setUTCDate(parsed.getUTCDate() - ((parsed.getUTCDay() + 6) % 7));
    return parsed.toISOString().slice(0, 10);
  };
  const weekStart = (origin, week) => {
    const number = Number(week);
    if (!Number.isInteger(number) || number < 1) throw Error('주차를 확인하세요.');
    const parsed = date(monday(origin));
    parsed.setUTCDate(parsed.getUTCDate() + (number - 1) * 7);
    return parsed.toISOString().slice(0, 10);
  };
  const weekNumber = (value, origin) => {
    const difference = date(value).getTime() - date(monday(origin)).getTime();
    return Math.floor(difference / 604800000) + 1;
  };
  const weekChoices = (origin, data, selected = 1) => {
    weekStart(origin, selected);
    const rows = Array.isArray(data) ? data : data?.items || [];
    const ends = rows.map(row => row.planned_finish || row.effective_finish || row.finish || row.planned_start || row.start).filter(Boolean).sort();
    const count = Math.max(1, Number(selected), ends.length ? weekNumber(ends.at(-1), origin) : 1);
    return Array.from({length: count}, (_, index) => {
      const week = index + 1, start = weekStart(origin, week), finish = date(start);
      finish.setUTCDate(finish.getUTCDate() + 6);
      const end = finish.toISOString().slice(0, 10);
      const endLabel = end.slice(0,4) === start.slice(0,4) ? end.slice(5) : end;
      return {week, start, end, label: 'W'+week+' · '+start.replaceAll('-', '.')+'–'+endLabel.replaceAll('-', '.')};
    });
  };
  const scheduleOrigin = data => {
    const rows = Array.isArray(data) ? data : data?.items || [];
    const starts = rows.map(row => row.original_start || row.start || row.planned_start)
      .filter(Boolean).sort();
    return starts.length ? monday(starts[0]) : null;
  };
  const queryWeek = (search, fallback = 1) => {
    const number = Number(search?.get('week'));
    return Number.isInteger(number) && number >= 1 && number <= 99 ? number : fallback;
  };
  const pickSite = (sites, requested) => {
    if (!requested) return sites[0] || null;
    const selected = sites.find(item => item.code === requested);
    if (!selected) throw Error('요청한 매장에 대한 조회 권한이 없습니다.');
    return selected;
  };
  const link = (page, values = {}) => {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(values)) {
      if (value !== undefined && value !== null && value !== '') query.set(key, String(value));
    }
    return page + (query.toString() ? '?' + query.toString() : '');
  };
  const submissionPhotos = event => ['submission','resubmission'].includes(event?.event_type)
    ? (event.files || []).filter(file=>file.kind==='photo') : [];
  function renderPhotoEvidence(event,esc,formatDate) {
    const files=submissionPhotos(event);if(!files.length)return '';
    const details=event.details||{},attempt=details.attempt??1;
    return '<article class="field-evidence"><header><strong>'+esc(attempt)+'차 제출'+(details.progress_percent!==undefined?' · '+esc(details.progress_percent)+'%':'')+'</strong><span>촬영 '+esc(formatDate(details.captured_at||event.occurred_at))+'</span><span>제출 '+esc(formatDate(event.occurred_at))+'</span></header>'+(event.body?'<p>'+esc(event.body)+'</p>':'')+'<div class="field-evidence-grid">'+files.map(file=>'<figure><button type="button" class="field-evidence-open" data-evidence-file="'+esc(file.id)+'" aria-label="'+esc(attempt)+'차 제출 사진 원본 크게 보기"><img data-evidence-thumb="'+esc(file.id)+'" alt="'+esc(attempt)+'차 제출 사진"><span class="field-evidence-status">미리보기 불러오는 중…</span></button><figcaption>'+esc(file.filename||'제출 사진')+'</figcaption></figure>').join('')+'</div></article>';
  }
  async function history(api,code,schedule,id,{active=()=>true}={}) {
    if(!active())return null;
    let page=await api.history(code,schedule,id);if(!active())return null;
    const items=[];let total=page.total;
    if(!Number.isSafeInteger(total)||total<0)throw Error('이력 건수를 확인할 수 없습니다. 다시 열어 주세요.');
    while(true){
      if(!Array.isArray(page.items)||(!page.items.length&&items.length<total))throw Error('이력이 변경되었거나 일부를 불러오지 못했습니다. 다시 열어 주세요.');
      items.push(...page.items);
      if(items.length>=total)return {items,total};
      if(!active())return null;
      page=await api.request(api.task(code,schedule,id)+'/history?limit=100&offset='+items.length);
      if(!active())return null;
    }
  }
  function entryPhotoIds(tasks,limit=6){
    const priority=task=>['rejected','field_confirmation_required'].includes(task.status)?0:1;
    const ids=(tasks||[]).slice().sort((a,b)=>priority(a)-priority(b)).flatMap(task=>(task.latest_submission?.files||[])
      .filter(file=>file.kind==='photo'&&typeof file.id==='string'&&file.id).map(file=>file.id));
    return [...new Set(ids)].slice(0,Math.max(0,Math.min(6,Number.isInteger(limit)?limit:6)));
  }
  async function prepareEntryPhotos(loader,site,tasks,{active=()=>true}={}){
    if(!active())return null;
    const ids=entryPhotoIds(tasks);
    const results=await Promise.allSettled(ids.map(id=>{
      try{return loader.url(site,id,{original:false})}catch(error){return Promise.reject(error)}
    }));
    if(!active())return null;
    const ready=results.filter(result=>result.status==='fulfilled').length;
    return {requested:ids.length,ready,failed:results.length-ready};
  }
  return {date, monday, weekStart, weekNumber, weekChoices, scheduleOrigin, queryWeek, pickSite, link, submissionPhotos, renderPhotoEvidence, history, entryPhotoIds, prepareEntryPhotos};
})();
if (typeof module !== 'undefined') module.exports = FieldAPI;
(() => {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  const query = new URLSearchParams(window.location.search);
  const awsMode = query.get('mode') === 'aws';
  const apiMode = awsMode || query.get('mode') === 'api';
  const $ = s => document.querySelector(s), U = window.DemoUI, esc = window.ALOHA.esc;
  const requestedSite = query.get('site');
  const initialWeek = FieldAPI.queryWeek(query, awsMode ? 6 : 1);
  const scopedLink = (page, values = {}) => FieldAPI.link(page, {
    ...values, site: values.site || site?.code || requestedSite,
  });
  const displayName = s => s?.name || s?.code || '매장';
  if (!apiMode) return;
  document.body.classList.add('field-api-mode', 'field-report-open');
  document.body.dataset.entryReady='false';
  let api, sites = [], site, schedule, home, photoUrl, liveActions, generation=0,selectedTask=null;
  let evidenceVersion=0,taskPhotos,closeEvidence;
  function clearEvidence(){evidenceVersion++;closeEvidence?.();closeEvidence=null;taskPhotos?.reset(evidenceVersion);}
  function evidenceDate(value){
    const parsed=new Date(value);return Number.isFinite(+parsed)?new Intl.DateTimeFormat('ko-KR',{timeZone:site.timezone,dateStyle:'short',timeStyle:'short'}).format(parsed):String(value||'—');
  }
  function openEvidenceOriginal(code,id,title){
    const originals=ProjectPhotoLoader.create({api});
    const dialog=U.dialog(title||'제출 사진','<p role="status">원본 사진을 불러오는 중…</p><div class="photo-original-frame" data-media-state="loading"><img class="field-evidence-original" alt="'+esc(title||'제출 사진')+'" hidden></div>',{onClose:()=>{originals.dispose();closeEvidence=null;}});
    closeEvidence=dialog.close;
    originals.url(code,id,{original:true}).then(url=>{
      if(!dialog.el.isConnected)return;const img=dialog.el.querySelector('img');
      img.onload=()=>{if(dialog.el.isConnected)dialog.el.querySelector('[role=status]')?.remove()};
      img.onerror=()=>{if(dialog.el.isConnected)dialog.el.querySelector('[role=status]').textContent=window.AlohaI18n?.locale().startsWith('en')?'Unable to load photo. Close and reopen to retry.':'사진을 불러오지 못했습니다. 닫고 다시 열어 주세요.'};
      img.src=url;img.hidden=false;
    }).catch(error=>{if(error.name!=='AbortError'&&dialog.el.isConnected){dialog.el.querySelector('img').dispatchEvent(new Event('error'));dialog.el.querySelector('[role=status]').textContent='사진을 불러오지 못했습니다. 닫고 다시 열어 주세요.';}});
  }
  function bindEvidence(root,loader,code){
    root.querySelectorAll('[data-evidence-file]').forEach(button=>{
      const img=button.querySelector('img'),status=button.querySelector('.field-evidence-status');
      img.onload=()=>{button.dataset.loaded='true';status.textContent='원본 크게 보기';};
      img.onerror=()=>{button.dataset.loaded='false';status.textContent='미리보기 실패 · 원본 열기';};
      loader.bind(img,{site:code,id:button.dataset.evidenceFile});
      button.onclick=()=>openEvidenceOriginal(code,button.dataset.evidenceFile,img.alt);
    });
  }
  $('.field-footer').textContent = '운영 API 연결 · 입력한 인증값은 현재 페이지 메모리에만 보관합니다.';
  $('.field-brand').href = scopedLink('02-field-submission.html', {mode: awsMode ? 'aws' : 'api'});
  $('.field-return').innerHTML = '<a id="field-nav-link" href="'+scopedLink('02-field-submission.html')+'">시연 화면으로 돌아가기</a>';
  const scheduleOrigins = new Map(), scheduleWeekTasks = new Map();
  let selectedWeek = initialWeek;
  const preload=AlohaTaskPreload.create();
  const scheduleKey = id => (site?.code || '') + '\u0000' + id;
  async function scheduleOriginFor(id) {
    const key = scheduleKey(id);
    if (scheduleOrigins.has(key)) return scheduleOrigins.get(key);
    const data = await api.tasks(site.code, id);
    const origin = FieldAPI.scheduleOrigin(data);
    scheduleOrigins.set(key, origin);
    return origin;
  }
  const currentOrigin = () => scheduleOrigins.get(scheduleKey(schedule)) || null;
  const currentWeek = () => home && currentOrigin()
    ? FieldAPI.weekNumber(home.period_start, currentOrigin()) : selectedWeek;
  const chatChanged=()=>window.dispatchEvent(new Event('aloha:context-changed'));
  window.AWSChatContext=()=>({api,site,schedule,role:'field',mode:awsMode?'aws':'api',selected:selectedTask,ready:!!home,start:home?.period_start,week:home?currentWeek():null,name:site?displayName(site):'',openTask:async(id,w)=>{if(!home)return;const origin=currentOrigin()||FieldAPI.monday(home.period_start);const start=FieldAPI.weekStart(origin,w);if(home.period_start!==start){selectedWeek=w;await loadHome();}if(home)await openTask(id);}});
  const labels = {planned: '보고 전', ai_observing: 'AI 관측 중', field_confirmation_required: '현장 확인 필요',
    rejected: '보완 필요', confirmed: '완료 확인', accepted: '진행 보고 수락', review_pending: '본사 검토 중',
    completion_requested: '완료 확인 요청', observation_review_pending: '본사 AI 검토 중', ai_observation_accepted: 'AI 관측 수락'};
  $('#field-detail').innerHTML = '<p class="eyebrow">API CONNECTION</p><h2>현장 계정으로 연결</h2><p class="field-note">연결된 매장의 실제 공정표와 작업을 불러옵니다.</p><form id="api-connect"><label>API 서버 주소<input name="base" type="url" value="http://127.0.0.1:8002" required></label><label>현장 계정 인증 토큰<input name="token" type="password" autocomplete="off" required></label><button class="field-send">연결하기</button><p class="field-error" role="alert"></p></form>';
  $('#api-connect').onsubmit = async e => {
    e.preventDefault(); const form = e.currentTarget; const button = e.submitter; button.disabled = true;
    try {
      api = awsMode ? (await AWSConnection.open('field')).api : new window.ProjectAPI({baseUrl: form.elements.base.value, token: form.elements.token.value});
      taskPhotos?.dispose();taskPhotos=ProjectPhotoLoader.create({api});taskPhotos.reset(evidenceVersion);
      sites = await api.sites();
      if (!sites.length) throw Error('연결된 매장이 없습니다. 계정의 매장 권한을 확인해 주세요.');
      site = FieldAPI.pickSite(sites, requestedSite);
      form.elements.token.value = '';
      $('.field-return').innerHTML = '<label>매장<select id="api-site"></select></label><label>공정표<select id="api-schedule"></select></label><label>조회 주차<select id="api-week" aria-label="조회 주차" style="min-width:220px;max-width:100%"></select></label><a id="field-nav-link" href="'+scopedLink('02-field-submission.html')+'">시연으로</a>';
      $('#api-site').innerHTML = sites.map(s => '<option value="'+esc(s.code)+'">'+esc(displayName(s))+'</option>').join('');
      $('#api-site').value = site.code;
      $('.field-brand').href=scopedLink('02-field-submission.html',{mode:awsMode ? 'aws' : 'api'});
      if(awsMode){
        $('.field-footer').textContent='제출·검토·요청은 로그인한 계정으로 기록됩니다.';
        $('.field-brand').href=scopedLink('02-field-submission.html',{mode:'aws'});
        const header=$('.field-header'),account=header.querySelector('a:not(.field-brand)')||header.appendChild(document.createElement('a'));
        account.href='/login';account.textContent='계정 · 로그아웃';
      }
      $('#api-site').onchange = () => loadSchedules().catch(error=>U.toast(error.message));
      $('#api-schedule').onchange = async () => {
        clearEvidence();selectedTask=null;
        await loadHome();
      };
      $('#api-week').onchange = () => { const origin=currentOrigin(); if(origin)selectedWeek=FieldAPI.weekNumber($('#api-week').value,origin); loadHome(); };
      if(awsMode){const settings=document.createElement('details');settings.className='field-connection-settings';const content=document.createElement('div');while($('.field-return').firstChild)content.append($('.field-return').firstChild);settings.innerHTML='<summary>매장·주차 선택</summary>';settings.append(content);$('.field-return').append(settings);}
      const requestsButton=document.createElement('button');requestsButton.className='plain-history';requestsButton.textContent='일정·작업 변경 요청';requestsButton.type='button';requestsButton.onclick=requestList;$('.field-return').prepend(requestsButton);
      await loadSchedules();
    } catch (error) { document.body.setAttribute('data-load-error','true');if (form.isConnected) form.querySelector('[role=alert]').textContent = error.message; else U.toast(error.message); }
    finally { button.disabled = false; }
  };
  if(awsMode){const form=$('#api-connect');form.hidden=true;$('#field-detail .eyebrow').textContent='현장 연결';$('#field-detail h2').textContent='';form.onsubmit({preventDefault(){},currentTarget:form,submitter:form.querySelector('button')});}
  async function loadSchedules() {
    clearEvidence();const current=++generation;site = FieldAPI.pickSite(sites, $('#api-site').value);
    scheduleOrigins.clear();scheduleWeekTasks.clear();
    $('.field-brand').href=scopedLink('02-field-submission.html',{mode:awsMode ? 'aws' : 'api'});
    if (!awsMode) $('#field-nav-link').href=scopedLink('02-field-submission.html');
    if (awsMode) $('.field-header > a:last-of-type').href='/login';
    home=null;$('#field-tasks').innerHTML='<p class="field-note">공정표를 불러오는 중…</p>';$('#field-stats').innerHTML='';
    $('.field-title h1').textContent=displayName(site);
    const rows = await api.schedules(site.code);if(current!==generation)return;
    for (const row of rows) {
      if ('first_task_start' in row) scheduleOrigins.set(scheduleKey(row.id), row.first_task_start ? FieldAPI.monday(row.first_task_start) : null);
    }
    $('#api-schedule').innerHTML = rows.map(r => '<option value="'+r.id+'">'+esc(r.version)+'</option>').join('');
    if (!rows.length) { document.body.classList.add('field-report-open');$('#field-detail').innerHTML = '<h2>'+esc(site.name)+'</h2><p class="field-note">연결된 공정표가 없습니다.</p>'; return; }
    schedule = $('#api-schedule').value;
    selectedWeek = initialWeek;
    await loadHome();
  }
  async function loadHome() {
    try {
      clearEvidence();const current=++generation;schedule = $('#api-schedule').value;
      document.body.dataset.ready='false';document.body.dataset.entryReady='false';
      const origin = await scheduleOriginFor(schedule); if(current!==generation)return;
      if (!origin) throw Error('공정표 작업 날짜가 없어 주차를 선택할 수 없습니다.');
      const key = scheduleKey(schedule), cached = scheduleWeekTasks.get(key);
      let rows = cached?.rows;
      if (!cached || Date.now() - cached.loadedAt > 60000) {
        rows = await api.tasks(site.code, schedule);
        if(current!==generation)return;
        scheduleWeekTasks.set(key, {rows, loadedAt:Date.now()});
      }
      const choices = FieldAPI.weekChoices(origin, rows, selectedWeek);
      $('#api-week').innerHTML = choices.map(item=>'<option value="'+item.start+'">'+item.label+'</option>').join('');
      $('#api-week').value = FieldAPI.weekStart(origin, selectedWeek);
      preload.cancel();home=null;selectedTask=null;chatChanged();$('#field-tasks').innerHTML='<p class="field-note">이번 주 작업을 불러오는 중…</p>';$('#field-stats').innerHTML='';
      const loaded = await api.fieldHome(site.code, schedule, $('#api-week').value);if(current!==generation)return;home=loaded;
      FieldAPI.prepareEntryPhotos(taskPhotos,site.code,home.tasks,{active:()=>current===generation}).then(result=>{
        if(!result||current!==generation)return;
        document.body.dataset.entryPreviewsRequested=String(result.requested);document.body.dataset.entryPreviewsReady=String(result.ready);
        document.body.dataset.entryReady='true';
      }).catch(()=>{if(current===generation)document.body.dataset.entryReady='true';});
      const weekNumber = FieldAPI.weekNumber(home.period_start, origin || home.period_start); selectedWeek=weekNumber;
      if(awsMode)liveActions=AWSActions({api,session:{schedule_id:schedule},site,refresh:loadHome,onError:e=>U.toast(e.message),actor:'field',week:()=>currentWeek()});
      if(awsMode){$('#field-nav-link').href=scopedLink('02-field-submission.html',{mode:'aws',week:weekNumber});$('#field-nav-link').textContent='현장 작업 목록';}
      $('.field-title h1').textContent = displayName(site);
      $('.field-title .eyebrow').textContent = String(site.code || '').toUpperCase() + ' · FIELD';
      const localToday=new Intl.DateTimeFormat('ko-KR',{timeZone:home.timezone,month:'2-digit',day:'2-digit',weekday:'short'}).format(new Date());
      $('.field-week').innerHTML = '<strong>제'+weekNumber+'주</strong><span>'+esc(home.period_start.slice(5).replace('-','.'))+' — '+esc(home.period_finish.slice(5).replace('-','.'))+'</span><small>현장 오늘<br>'+esc(localToday)+'</small>';
      $('#field-stats').innerHTML = [['이번 주 작업', home.counts.total], ['내 확인 필요', home.counts.needs_field_action], ['보고 완료', home.tasks.filter(t=>!!t.latest_submission||t.status==='confirmed').length]].map(([label,n]) => '<div><span>'+label+'</span><strong>'+n+'<small>개</small></strong></div>').join('');
      renderList('all');
      document.body.classList.remove('field-report-open');document.body.dataset.ready='true';chatChanged();
    } catch (error) { document.body.setAttribute('data-load-error','true');document.body.classList.add('field-report-open');$('#field-detail').innerHTML='<h2>작업을 불러오지 못했습니다.</h2><p class="field-note">'+esc(error.message)+'</p><button class="field-send" id="api-retry">다시 불러오기</button>';$('#api-retry').onclick=loadHome; }
  }
  function renderList(filter) {
    const reportNeeded = new Set((home.report_readiness?.tasks||[]).filter(t=>t.needs_manager_photo).map(t=>t.task_id));
    const items = home.tasks.filter(t => filter === 'all' || (filter === 'action' ? reportNeeded.has(t.id)||['planned','rejected','field_confirmation_required'].includes(t.status) : !!t.latest_submission));
    $('#task-count').textContent = items.length+'개';
    const priority=t=>['field_confirmation_required','rejected'].includes(t.status)?0:['completion_requested','review_pending','accepted'].includes(t.status)?1:t.status==='confirmed'?4:2;
    items.sort((a,b)=>priority(a)-priority(b));
    $('#field-tasks').innerHTML=items.map(t=>'<button class="field-task" data-api-task="'+esc(t.id)+'"><div class="task-meta"><span class="task-id">ID '+esc(t.source_task_id||'—')+'</span><span class="review-source-chip '+AWSView.source(t)+'">'+(AWSView.source(t)==='ai'?'AI 관측':'현장 증빙')+'</span></div><h3>'+esc(t.task_name)+'</h3><div class="task-bottom"><span class="task-date">'+esc(t.planned_start.slice(5).replace('-','.'))+' – '+esc(t.planned_finish.slice(5).replace('-','.'))+'</span><span class="field-pill '+(t.status==='confirmed'?'done':priority(t)===0?'amber':priority(t)===1?'green':t.processing_route==='ai'?'ai':'muted')+'">'+esc(labels[t.status]||t.status)+'</span></div><footer><b>'+(t.latest_submission?'보낸 내용 보기 →':'보고하기 →')+'</b></footer></button>').join('')||'<p class="field-note">해당하는 작업이 없습니다.</p>';
    preload.run(items,t=>api.taskDetail(site.code,schedule,t.id,home.period_start));
    document.querySelectorAll('[data-api-task]').forEach(b => {b.onclick=()=>openTask(b.dataset.apiTask);b.onpointerenter=()=>api.taskDetail(site.code,schedule,b.dataset.apiTask,home.period_start).catch(()=>{});});
    document.querySelectorAll('[data-api-task]').forEach(b=>{if(reportNeeded.has(b.dataset.apiTask)){const pill=b.querySelector('.field-pill');pill.textContent='보고서 사진 필요';pill.className='field-pill amber';}});
  }
  document.querySelectorAll('[data-filter]').forEach(b => b.onclick = () => {
    if (!home) return;
    document.querySelectorAll('[data-filter]').forEach(x => x.setAttribute('aria-pressed', String(x===b)));
    renderList(b.dataset.filter);
  });
  async function openTask(id) {
    try {
      clearEvidence();const version=evidenceVersion,current=generation,code=site.code,scheduleId=schedule;const selection=selectedTask=id;const task = await api.taskDetail(code, scheduleId, id, home.period_start);if(current!==generation||selectedTask!==selection||version!==evidenceVersion)return;chatChanged();
      if (photoUrl) URL.revokeObjectURL(photoUrl);
      let photo, uploaded, uploadId, submissionId = crypto.randomUUID(), photoVersion = 0, submitting = false;
      const periodStart = home.period_start;
      document.body.classList.add('field-report-open');
      const handoff = task.handoffs[0], last = task.latest_submission;
      $('#field-detail').innerHTML = '<button type="button" id="field-back">← 이번 주 작업 목록</button><div class="field-detail-heading"><div><p class="eyebrow">WORK REPORT · ID '+esc(task.source_task_id||'—')+'</p><h2>'+esc(task.task_name)+'</h2></div><span class="field-pill">'+esc(labels[task.status])+'</span></div><p class="field-meta">계획 '+esc(task.planned_start)+' — '+esc(task.planned_finish)+'</p>'+
        (handoff?'<div class="field-handoff"><strong>AI 탐지 불가 · 현장 자동 이관</strong><b>'+esc(handoff.details.target_key)+'</b><p>'+esc(handoff.body)+'</p></div>':'')+
        (task.status==='rejected'?'<div class="field-rejection"><strong>반려 사유</strong><p>'+esc(task.latest_review.body)+'</p></div>':'')+
        '<div class="field-last"><span>'+(last?'최근 보고 '+esc(last.details.progress_percent)+'%':'아직 제출한 보고가 없습니다.')+'</span><button type="button" id="api-history">사진·검토 이력 ↗</button></div>'+
        (last?'<section class="field-submitted"><h3>최근 제출 사진</h3>'+FieldAPI.renderPhotoEvidence(last,esc,evidenceDate)+'</section>':'')+
        '<form id="api-report"><div class="field-label"><label for="api-photo">01 사진 증빙</label></div><div class="field-photo"><img id="api-preview" alt="제출할 사진" hidden><div id="photo-empty"><span>＋</span><strong>작업 상태를 촬영해 주세요</strong></div></div><div class="field-photo-actions"><label class="field-upload" for="api-photo">사진 촬영 · 선택<input id="api-photo" type="file" accept="image/jpeg,image/png,image/webp" capture="environment"></label></div><label class="api-captured">촬영 시각 · 기기 시간<input type="datetime-local" id="api-captured" required></label><div class="field-label"><label for="progress">02 작업 진행률</label><span>작업 전체 기준 · 기본 100%</span></div><div class="field-progress"><input id="progress" type="number" min="0" max="100" step="any" inputmode="decimal" value="100" required><span>%</span><strong id="progress-label">설치 완료 보고</strong></div><div class="field-quick">'+[0,25,50,75,100].map(n=>'<button type="button" data-percent="'+n+'" aria-pressed="'+(n===100)+'">'+n+'%</button>').join('')+'</div><div class="field-label"><label for="reason">03 작업 내용 · 남은 작업</label><span id="reason-hint">선택</span></div><textarea id="reason" rows="3" maxlength="4000"></textarea><p class="field-error" role="alert"></p><button class="field-send" id="api-send">100% 완료 확인 요청 보내기</button><p class="field-note">100% 보고는 본사 확인 후 완료 처리됩니다.</p></form>';
      bindEvidence($('#field-detail'),taskPhotos,code);
      $('#field-back').onclick = () => { clearEvidence();selectedTask=null; document.body.classList.remove('field-report-open'); };
      const changeButton=document.createElement('button');changeButton.type='button';changeButton.className='field-change-button';changeButton.textContent='필요하면 일정·작업 조정 요청';changeButton.onclick=()=>composeChange(code,scheduleId,task);$('#api-report').append(changeButton);
      const local = new Date(); local.setMinutes(local.getMinutes()-local.getTimezoneOffset()); $('#api-captured').value = local.toISOString().slice(0,16);
      $('#api-history')?.addEventListener('click', async () => {
        const previews=ProjectPhotoLoader.create({api});let alive=true;
        const dialog=U.dialog('사진·검토 이력','<p role="status">이전 제출 사진과 검토 이력을 불러오는 중…</p>',{onClose:()=>{alive=false;previews.dispose();closeEvidence=null;}});closeEvidence=dialog.close;
        const active=()=>alive&&dialog.el.isConnected&&current===generation&&selectedTask===id&&version===evidenceVersion;
        try {
          const rows=await FieldAPI.history(api,code,scheduleId,id,{active});if(!rows||!active())return;
          const submissions=rows.items.filter(e=>FieldAPI.submissionPhotos(e).length).reverse();
          dialog.el.querySelector('.dialog-content').innerHTML='<p class="field-note">이 작업의 제출 사진입니다. 이전 회차는 보관되며 최신 제출을 검토합니다. 원본은 사진을 누르면 불러옵니다.</p>'+(submissions.length?submissions.map(e=>FieldAPI.renderPhotoEvidence(e,esc,evidenceDate)).join(''):'<p class="field-note">이 작업에 보관된 제출 사진이 없습니다.</p>')+'<div class="history-events">'+rows.items.slice().reverse().map(e=>'<p><b>'+esc(e.event_type)+'</b> '+esc(evidenceDate(e.occurred_at))+' '+esc(e.body||'')+' '+(e.details?.progress_percent!==undefined?esc(e.details.progress_percent)+'%':'')+'</p>').join('')+'</div>';
          bindEvidence(dialog.el,previews,code);
        }catch(error){if(active())dialog.el.querySelector('[role=status]').textContent=error.message;}
      });
      const form = $('#api-report'), send = $('#api-send'), alert = form.querySelector('[role=alert]');
      const active = () => form.isConnected && current === generation && selectedTask === id && version === evidenceVersion;
      const canSubmit = site.role === 'field';
      send.disabled = true;
      $('#api-photo').onchange = async e => {
        const version = ++photoVersion, selected = e.target.files[0];
        photo = uploaded = null;
        send.disabled = true;
        if (photoUrl) URL.revokeObjectURL(photoUrl);
        photoUrl = null;
        $('#api-preview').removeAttribute('src'); $('#api-preview').hidden = true; $('#photo-empty').hidden = false;
        if (!selected) { alert.textContent = ''; return; }
        alert.textContent = '사진을 준비하는 중…';
        try {
          const blob = await U.photoFile(selected, {asBlob:true});
          if (!active() || version !== photoVersion) return;
          photo = new File([blob], 'evidence.jpg', {type:'image/jpeg'});
          photoUrl = URL.createObjectURL(photo); $('#api-preview').src = photoUrl; $('#api-preview').hidden = false; $('#photo-empty').hidden = true;
          uploadId = crypto.randomUUID(); submissionId = crypto.randomUUID();
          send.disabled = !canSubmit;
          alert.textContent = '';
        } catch(error) { if (active() && version === photoVersion) alert.textContent = error.message; }
      };
      const progress = $('#progress');
      function updateProgress() {
        const done = progress.valueAsNumber === 100;
        $('#reason').required = !done; $('#reason-hint').textContent = done?'선택':'남은 작업 사유 필수';
        $('#progress-label').textContent = done?'설치 완료 보고':'진행 중 보고';
        $('#api-send').textContent = done?'100% 완료 확인 요청 보내기':'진행률 '+progress.value+'% 보고 보내기';
        document.querySelectorAll('[data-percent]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.percent)===progress.valueAsNumber)));
        submissionId = crypto.randomUUID();
      }
      progress.oninput = updateProgress;
      document.querySelectorAll('[data-percent]').forEach(b=>b.onclick=()=>{progress.value=b.dataset.percent;updateProgress();});
      $('#reason').oninput = () => { submissionId=crypto.randomUUID(); };
      $('#api-captured').oninput = () => { submissionId=crypto.randomUUID(); };
      if (site.role!=='field') { $('#api-send').disabled=true; $('#api-report [role=alert]').textContent='현장 담당자 계정으로 연결하면 제출할 수 있습니다.'; }
      form.onsubmit = async e => {
        e.preventDefault();
        if (!active() || !canSubmit || !photo || submitting) return;
        submitting = true;
        const controls = Array.from(form.elements).filter(control => !control.disabled);
        for (const control of controls) control.disabled = true;
        try {
          const payload = {id:submissionId, progress_percent:progress.valueAsNumber, reporting_week_start:periodStart,
            captured_at:new Date($('#api-captured').value).toISOString(), body:$('#reason').value, observation_id:handoff?.observation_id||null};
          alert.textContent = '사진과 진행률을 보내는 중…';
          uploaded ||= await api.upload(code, photo, {id:uploadId});
          await api.submit(code,scheduleId,id,{...payload,photo_file_ids:[uploaded.id]});
          U.toast('사진과 진행률을 본사에 보냈습니다.');
          if (active()) await loadHome();
        } catch(error) { if (active()) alert.textContent=error.message; }
        finally { submitting=false; for (const control of controls) control.disabled=false; }
      };
      window.scrollTo({top:0,behavior:'smooth'});
    } catch(error) { U.toast(error.message); }
  }
  async function attachments(input, cache, code) {
    const files=Array.from(input.files);
    if(files.length>5)throw Error('첨부파일은 5개까지 선택하세요.');
    const ids=[];
    for(const file of files){
      if(!cache.has(file))cache.set(file,{id:crypto.randomUUID(),result:null});
      const item=cache.get(file);item.result ||= await api.upload(code,file,{id:item.id,purpose:'attachment'});ids.push(item.result.id);
    }
    return ids;
  }
  async function composeChange(code,scheduleId,task) {
    if(awsMode&&liveActions)return liveActions.compose(task);
    try {
      const recipients=await api.participants(code);
      if(!recipients.length)throw Error('변경 요청을 보낼 상대 회사가 연결되어 있지 않습니다.');
      const d=U.dialog('일정·작업 조정 요청','<form id="api-change" class="api-change"><label>상대 회사<select name="recipient">'+recipients.map(r=>'<option value="'+r.id+'">'+esc(r.name)+'</option>').join('')+'</select></label><label>요청 구분<select name="kind"><option value="extension">추가 기간 요청</option><option value="schedule">일정 변경</option><option value="work">작업 변경</option></select></label><p class="field-note">현재 계획 '+esc(task.planned_start)+' — '+esc(task.planned_finish)+'</p><div id="api-dates"><label>요청 시작일<input type="date" name="start" value="'+esc(task.planned_start)+'"></label><label>요청 종료일<input type="date" name="finish" value="'+esc(task.planned_finish)+'"></label></div><label id="api-work" hidden>변경할 작업 내용<textarea name="work" maxlength="4000"></textarea></label><label>변경 사유<textarea name="reason" required maxlength="4000" placeholder="남은 작업, 지연 원인, 필요한 기간과 조치 계획을 적어 주세요."></textarea></label><label>관련 파일<input name="files" type="file" multiple accept=".jpg,.jpeg,.png,.webp,.pdf,.docx,.xlsx,.txt"></label><small>최대 5개 · 파일당 10MB</small><p role="alert" class="field-error"></p><button class="field-send">상대 회사에 요청 보내기</button></form>');
      const form=d.el.querySelector('form'),id=crypto.randomUUID(),cache=new Map();
      form.elements.kind.onchange=()=>{const work=form.elements.kind.value==='work';d.el.querySelector('#api-dates').hidden=work;d.el.querySelector('#api-work').hidden=!work;form.elements.work.required=work;};
      form.onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{
        const kind=form.elements.kind.value;
        const body={id,recipient_org_id:form.elements.recipient.value,request_type:kind,expected_start:task.planned_start,expected_finish:task.planned_finish,reason:form.elements.reason.value,
          file_ids:await attachments(form.elements.files,cache,code),proposed_work:kind==='work'?form.elements.work.value:null,
          proposed_start:kind==='schedule'?form.elements.start.value:null,proposed_finish:kind==='work'?null:form.elements.finish.value};
        const created=await api.createChange(code,scheduleId,task.id,body);d.close();await requestThread(code,scheduleId,created.id);
      }catch(error){form.querySelector('[role=alert]').textContent=error.message;button.disabled=false;}};
    } catch(error){U.toast(error.message);}
  }
  async function requestList(){
    if(awsMode&&liveActions)return liveActions.requestList();
    if(!site||!schedule)return;
    const code=site.code,scheduleId=schedule;
    try{
      const data=await api.changeRequests(code,scheduleId);
      const d=U.dialog('일정·작업 요청과 대화','<div class="api-request-list">'+(data.items.map(r=>'<button data-request="'+r.id+'"><strong>'+esc(r.task_name)+' · '+esc({extension:'추가 기간 요청',schedule:'일정 변경',work:'작업 변경'}[r.request_type])+'</strong><span>'+esc(r.reason)+'</span><small>'+esc({pending:'응답 대기',applied:'수락·적용 완료',rejected:'반려',accepted:'수락'}[r.status])+'</small></button>').join('')||'<p>등록된 요청이 없습니다.</p>')+'</div>');
      d.el.querySelectorAll('[data-request]').forEach(b=>b.onclick=()=>{d.close();requestThread(code,scheduleId,b.dataset.request);});
    }catch(error){U.toast(error.message);}
  }
  async function requestThread(code,scheduleId,id){
    try{
      const item=await api.requestDetail(code,scheduleId,id),cache=new Map(),messageId=crypto.randomUUID();
      const d=U.dialog('변경 요청 · 대화','<div class="api-thread"><h3>'+esc(item.task_name)+'</h3><p>'+esc(item.reason)+'</p><p class="field-note">'+esc(item.proposed_work||((item.proposed_start||'')+' → '+(item.proposed_finish||'')))+'</p>'+item.messages.map(m=>'<article><strong>'+esc({message:'메시지',request_accept:'요청 수락',request_reject:'요청 반려',schedule_apply:'일정 반영',work_apply:'작업 반영'}[m.event_type]||m.event_type)+'</strong><small>'+esc(m.occurred_at)+'</small><p>'+esc(m.body||'')+'</p>'+m.files.map(f=>'<button data-download="'+f.id+'" data-name="'+esc(f.filename)+'">📎 '+esc(f.filename)+'</button>').join('')+'</article>').join('')+'<form id="api-message"><label>답변<textarea name="body" maxlength="4000"></textarea></label><label>파일 첨부<input name="files" type="file" multiple accept=".jpg,.jpeg,.png,.webp,.pdf,.docx,.xlsx,.txt"></label><p class="field-error" role="alert"></p><button class="field-send">답변 보내기</button></form>'+(item.can_decide?'<div class="api-decisions"><label>결정 사유 · 반려 시 필수<textarea id="api-decision-reason" maxlength="4000"></textarea></label><button data-decide="reject">반려</button><button data-decide="accept">수락하고 반영</button></div>':'')+'</div>');
      d.el.querySelectorAll('[data-download]').forEach(b=>b.onclick=async()=>{try{const blob=await api.file(code,b.dataset.download),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=b.dataset.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){U.toast(error.message);}});
      const form=d.el.querySelector('form');form.onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{await api.message(code,scheduleId,id,{id:messageId,body:form.elements.body.value,file_ids:await attachments(form.elements.files,cache,code)});d.close();requestThread(code,scheduleId,id);}catch(error){form.querySelector('[role=alert]').textContent=error.message;button.disabled=false;}};
      const decisionId=crypto.randomUUID();d.el.querySelectorAll('[data-decide]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{await api.decide(code,scheduleId,id,{id:decisionId,outcome:b.dataset.decide,body:d.el.querySelector('#api-decision-reason').value});d.close();await loadHome();requestThread(code,scheduleId,id);}catch(error){U.toast(error.message);b.disabled=false;}});
    }catch(error){U.toast(error.message);}
  }
  window.addEventListener('pagehide',()=>{clearEvidence();taskPhotos?.dispose();preload.cancel();if(photoUrl)URL.revokeObjectURL(photoUrl);});
  window.addEventListener('pageshow',event=>{if(event.persisted&&api){taskPhotos=ProjectPhotoLoader.create({api});loadHome();}});
})();
