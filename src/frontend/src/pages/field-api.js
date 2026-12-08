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

  function weekView(home,origin,progress=null,locale='ko'){
    const week=weekNumber(home.period_start,origin),en=locale.startsWith('en');
    const short=value=>value.slice(5).replace('-','.'),range=(start,finish)=>short(start)+' — '+(start.slice(0,4)===finish.slice(0,4)?short(finish):finish.replaceAll('-','.'));
    const referenceWeek=progress?.week,referenceStart=referenceWeek?weekStart(origin,referenceWeek):null;
    const referenceFinish=referenceStart?date(referenceStart):null;if(referenceFinish)referenceFinish.setUTCDate(referenceFinish.getUTCDate()+6);
    const referenceDay=progress?.date;
    return {week,weekLabel:en?'Week '+week:week+'주차',todoLabel:en?'Week '+week+' tasks':week+'주차 할 일',
      hint:en?'Review Week '+week+' tasks and report with photos and progress.':week+'주차 작업을 확인하고, 사진과 진행률로 보고하세요.',
      backLabel:en?'Week '+week+' task list':week+'주차 작업 목록',range:range(home.period_start,home.period_finish),
      referenceWeekLabel:referenceWeek?(en?'Week '+referenceWeek:referenceWeek+'주차'):'—',
      referenceRange:referenceStart?range(referenceStart,referenceFinish.toISOString().slice(0,10)):'',
      referenceCaption:progress?.basis==='demo'?(en?'Progress as of':'진행 기준'):(en?'Today at site':'현장 오늘'),
      referenceDateLabel:referenceDay?referenceDay.replaceAll('-','.')+' ('+new Intl.DateTimeFormat(en?'en-US':'ko-KR',{timeZone:'UTC',weekday:'short'}).format(date(referenceDay))+')':'—'};
  }
  function adjacentWeek(choices,start,direction){
    const index=choices.findIndex(item=>item.start===start);
    return index<0||![-1,1].includes(direction)?null:choices[index+direction]?.start||null;
  }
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

    const priority=task=>task.handoffs?.length||['rejected','field_confirmation_required'].includes(task.status)?0:1;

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

  function contextControls(fixed){

    return (fixed?'':'<label>매장<select id="api-site"></select></label><label>공정표<select id="api-schedule"></select></label>')+'<div class="field-week-navigator" role="group" aria-label="조회 주차" data-no-translate="true"><button type="button" id="api-week-prev" aria-label="이전 주차" disabled>‹</button><label class="field-week-picker"><span aria-hidden="true"><small data-field-week-caption>조회 주차</small><strong data-field-week-label>불러오는 중…</strong><span data-field-week-range></span></span><span class="field-week-caret" aria-hidden="true">⌄</span><select id="api-week" aria-label="조회 주차" disabled></select></label><button type="button" id="api-week-next" aria-label="다음 주차" disabled>›</button></div>';

  }

  function pickSchedule(rows,assigned){

    if(assigned&&!rows.some(row=>row.id===assigned))throw Error('배정된 공정표를 확인할 수 없습니다. 다시 로그인해 주세요.');

    return assigned||rows[0]?.id||null;

  }

  const reported=task=>task.status!=='rejected'&&(!!task.latest_submission||task.status==='confirmed');

  const needsFieldFollowup=task=>Boolean(task.handoffs?.length||['rejected','field_confirmation_required'].includes(task.status));
  const needsFieldAction=task=>task.status==='planned'||needsFieldFollowup(task);
  function taskList(tasks,filter,reportNeeded=new Set()){
    if(filter==='all')return tasks.filter(task=>!task.field_history_only);
    if(filter==='action')return tasks.filter(task=>reportNeeded.has(task.id)||needsFieldAction(task));
    return tasks.filter(reported);
  }
  function taskPriority(task){
    if(needsFieldFollowup(task))return 0;
    if(['completion_requested','review_pending','accepted'].includes(task.status))return 1;
    return task.status==='confirmed'?4:2;
  }
  function submissionCheck(task,progress,locale='ko'){

    if(!Number.isFinite(progress)||progress<0||progress>100)throw Error('진행률은 0~100 사이의 숫자여야 합니다.');

    const context=task.submission_context,last=task.latest_submission?.details?.kind==='weekly_snapshot'?null:task.latest_submission;

    const before=context?context.previous_progress_percent:last?.details?.progress_percent;

    const completed=context?context.requires_completed_confirmation===true:task.status==='confirmed';

    const decrease=Number.isFinite(before)&&progress<before,en=locale.startsWith('en'),messages=[];

    if(completed)messages.push(en?'HQ previously confirmed this task as completed. Submit new evidence for another review?':'본사에서 완료 확인한 작업입니다. 새 증빙으로 다시 보고하시겠습니까?');

    if(decrease)messages.push(en?`Progress decreases from the previous report of ${before}% to ${progress}%. Submit this value?`:`진행률이 직전 보고 ${before}%에서 ${progress}%로 낮아집니다. 이 수치로 보고하시겠습니까?`);

    return {title:en?'Confirm submission':'제출 내용 확인',message:messages.join('\n'),acceptLabel:en?'Confirm and submit':'확인하고 제출',cancelLabel:en?'Go back':'돌아가기',

      confirmation:messages.length?{previous_submission_id:context?(context.previous_submission_id??null):(last?.id??null),

        completion_event_id:context?.completion_event_id??null,completed_task:completed,progress_decrease:decrease}:null};

  }

  function fieldWork(home,allTasks){

    const tasks=new Map();

    for(const task of home.tasks.filter(task=>!task.field_carryover))tasks.set(task.id,{...task,field_carryover:false});

    for(const task of allTasks.filter(task=>task.status==='rejected'||task.handoffs?.length))if(!tasks.has(task.id))tasks.set(task.id,{...task,field_carryover:true});

    for(const task of allTasks.filter(task=>task.status==='confirmed'||task.submission_context?.is_reopened))if(!tasks.has(task.id))tasks.set(task.id,{...task,field_carryover:false,field_history_only:task.status==='confirmed'});

    const rows=[...tasks.values()];

    return {...home,tasks:rows,counts:{...home.counts,total:rows.filter(t=>!t.field_history_only).length,needs_field_action:rows.filter(needsFieldAction).length,review_pending:rows.filter(t=>['review_pending','completion_requested','observation_review_pending'].includes(t.status)).length}};

  }

  function rejectionNotifications(tasks){

    return tasks.filter(task=>task.status==='rejected').map(task=>{

      const review=task.latest_rejection||(task.latest_review?.event_type==='review_reject'?task.latest_review:null);

      return {id:review?.id||task.id+':rejected',task_id:task.id,task_name:task.task_name,source_task_id:task.source_task_id,

        body:review?.body||'본사에서 보완을 요청했습니다. 검토 이력을 확인하고 다시 제출해 주세요.',occurred_at:review?.occurred_at||null,carryover:!!task.field_carryover};

    });

  }

  async function allTasks(api,code,schedule,{active=()=>true}={}){

    const items=[],seen=new Set();

    while(active()){

      const page=await api.request(api.schedule(code,schedule)+'/tasks?limit=500&offset='+items.length);if(!active())return null;

      if(!Array.isArray(page.items)||page.items.length>500)throw Error('작업 목록이 변경되었습니다. 다시 불러와 주세요.');

      for(const task of page.items){if(task.id==null||seen.has(task.id))throw Error('작업 목록이 변경되었습니다. 다시 불러와 주세요.');seen.add(task.id);items.push(task)}

      if(page.items.length<500)return {items};

    }

    return null;

  }

  return {date, monday, weekStart, weekNumber, weekChoices, scheduleOrigin, queryWeek, weekView,adjacentWeek,pickSite, link, submissionPhotos, renderPhotoEvidence, history, entryPhotoIds, prepareEntryPhotos,contextControls,pickSchedule,reported,fieldWork,rejectionNotifications,allTasks,submissionCheck,taskList,taskPriority};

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

  let api, sites = [], site, schedule, home, photoUrl, liveActions, generation=0,selectedTask=null,assignment;

  let activeFilter='all',refreshingNotifications=false,notificationTimer;

  let homeRequest=0,homeLoading=false,homeContext=null,reportDirty=()=>false;

  let reportFeedbackRequest=0;

  const seenRejections=new Set();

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

  $('.field-return').innerHTML = '';

  const scheduleOrigins = new Map();

  let selectedWeek = initialWeek;

  const preload=AlohaTaskPreload.create();

  const scheduleKey = id => (site?.code || '') + '\u0000' + id;

  async function scheduleOriginFor(id) {

    const key = scheduleKey(id);

    if (scheduleOrigins.has(key)) return scheduleOrigins.get(key);

    const data = await FieldAPI.allTasks(api,site.code,id);

    const origin = FieldAPI.scheduleOrigin(data);

    scheduleOrigins.set(key, origin);

    return origin;

  }

  const currentOrigin = () => scheduleOrigins.get(scheduleKey(schedule)) || null;

  const currentWeek = () => home && currentOrigin()

    ? FieldAPI.weekNumber(home.period_start, currentOrigin()) : selectedWeek;

  const weekLocale=()=>window.AlohaI18n?.locale?.()||document.documentElement.lang||'ko';
  function syncWeekDisplay(){
    const picker=$('#api-week');if(!picker)return null;
    const origin=currentOrigin()||home?.period_start;
    const today=site?new Intl.DateTimeFormat('en-CA',{timeZone:site.timezone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()):null;
    const progress=home?AlohaTaskSummary.currentProgress(notificationTasks,origin,site.timezone,today):null;
    const view=home?FieldAPI.weekView(home,origin,site.lifecycle_status==='closed'?{...progress,week:null}:progress,weekLocale()):null;
    if(view)picker.value=home.period_start;
    const index=picker.selectedIndex,busy=homeLoading||!view,en=weekLocale().startsWith('en');
    picker.disabled=busy;picker.setAttribute('aria-label',en?'Select week':'조회 주차 선택');
    $('#api-week-prev').disabled=busy||index<=0;$('#api-week-next').disabled=busy||index<0||index>=picker.options.length-1;
    $('#api-week-prev').setAttribute('aria-label',en?'Previous week':'이전 주차');$('#api-week-next').setAttribute('aria-label',en?'Next week':'다음 주차');
    $('.field-week-navigator').setAttribute('aria-busy',String(homeLoading));
    $('.field-week-navigator').setAttribute('aria-label',en?'Week navigation':'조회 주차');
    $('[data-field-week-caption]').textContent=en?'SELECT WEEK':'조회 주차';
    if(!view){$('[data-field-week-label]').textContent=en?'Select week':'조회 주차';$('[data-field-week-range]').textContent='';return null;}
    $('[data-field-week-label]').textContent=view.weekLabel;$('[data-field-week-range]').textContent=view.range;
    const summary=$('.field-week');summary.dataset.noTranslate='true';
    summary.innerHTML='<strong>'+esc(view.referenceWeekLabel)+'</strong><span>'+esc(view.referenceRange)+'</span><small>'+esc(view.referenceCaption)+'<br>'+esc(view.referenceDateLabel)+'</small>';
    for(const [selector,text] of [['.field-section-title h2',view.todoLabel],['.field-section-title .eyebrow','WEEK '+String(view.week).padStart(2,'0')],['.field-title p:not(.eyebrow)',view.hint],['#field-back','← '+view.backLabel]]){
      const node=$(selector);if(node){node.dataset.noTranslate='true';node.textContent=text;}
    }
    return view;
  }
  function requestWeek(start){
    if(homeLoading||!currentOrigin()||!Array.from($('#api-week').options).some(o=>o.value===start))return;
    if(home?.period_start===start)return;
    selectedWeek=FieldAPI.weekNumber(start,currentOrigin());if(home)$('#api-week').value=home.period_start;loadHome();
  }
  document.addEventListener('aloha:language-changed',()=>{if(home)renderFieldStats();});
  const chatChanged=()=>{window.dispatchEvent(new Event('aloha:context-changed'));};

  window.AWSChatContext=()=>({api,site,schedule,role:site?.role||'field',mode:awsMode?'aws':'api',selected:selectedTask,ready:!!home,start:home?.period_start,week:home?currentWeek():null,name:site?displayName(site):'',openTask:async(id,w)=>{if(!home)return;const origin=currentOrigin()||FieldAPI.monday(home.period_start);const start=FieldAPI.weekStart(origin,w);if(home.period_start!==start){selectedWeek=w;await loadHome();}if(home)await openTask(id);}});

  const labels = {planned: '보고 전', ai_observing: 'AI 관측 중', field_confirmation_required: '현장 확인 필요',

    rejected: '보완 필요', confirmed: '완료 확인', accepted: '진행 보고 수락', review_pending: '본사 검토 중',

    completion_requested: '완료 확인 요청', observation_review_pending: '본사 AI 검토 중', ai_observation_accepted: 'AI 관측 수락'};

  $('#field-detail').innerHTML = '<p class="eyebrow">API CONNECTION</p><h2>현장 계정으로 연결</h2><p class="field-note">연결된 매장의 실제 공정표와 작업을 불러옵니다.</p><form id="api-connect"><label>API 서버 주소<input name="base" type="url" value="http://127.0.0.1:8002" required></label><label>현장 계정 인증 토큰<input name="token" type="password" autocomplete="off" required></label><button class="field-send">연결하기</button><p class="field-error" role="alert"></p></form>';

  $('#api-connect').onsubmit = async e => {

    e.preventDefault(); const form = e.currentTarget; const button = e.submitter; button.disabled = true;

    try {

      if(awsMode){const connection=await AWSConnection.open('field');api=connection.api;assignment=connection.session;}

      else api=new window.ProjectAPI({baseUrl: form.elements.base.value, token: form.elements.token.value});

      taskPhotos?.dispose();taskPhotos=ProjectPhotoLoader.create({api});taskPhotos.reset(evidenceVersion);

      sites = await api.sites();

      if (!sites.length) throw Error('연결된 매장이 없습니다. 계정의 매장 권한을 확인해 주세요.');

      site = FieldAPI.pickSite(sites, awsMode?assignment.site_code:requestedSite);

      chatChanged();

      form.elements.token.value = '';

      $('.field-return').innerHTML = FieldAPI.contextControls(awsMode);

      if(!awsMode){$('#api-site').innerHTML=sites.map(s=>'<option value="'+esc(s.code)+'">'+esc(displayName(s))+'</option>').join('');$('#api-site').value=site.code;}

      $('.field-brand').href=scopedLink('02-field-submission.html',{mode:awsMode ? 'aws' : 'api'});

      if(awsMode){

        $('.field-footer').textContent='제출·검토·요청은 로그인한 계정으로 기록됩니다.';

        $('.field-brand').href=scopedLink('02-field-submission.html',{mode:'aws'});

        const header=$('.field-header'),account=header.querySelector('a:not(.field-brand)')||header.appendChild(document.createElement('a'));

        account.href='/login';account.textContent='계정 · 로그아웃';

      }

      if(!awsMode){$('#api-site').onchange = () => loadSchedules().catch(error=>U.toast(error.message));

      $('#api-schedule').onchange = async () => {

        clearEvidence();selectedTask=null;

        await loadHome();

      };}

      $('#api-week').onchange=()=>requestWeek($('#api-week').value);
      for(const [id,direction] of [['api-week-prev',-1],['api-week-next',1]])$('#'+id).onclick=()=>{
        const choices=Array.from($('#api-week').options,o=>({start:o.value})),start=FieldAPI.adjacentWeek(choices,home?.period_start,direction);if(start)requestWeek(start);
      };
      const requestsButton=document.createElement('button');requestsButton.className='plain-history';requestsButton.textContent='일정·작업 변경 요청';requestsButton.type='button';requestsButton.onclick=requestList;$('.field-return').append(requestsButton);

      await loadSchedules();

    } catch (error) { document.body.setAttribute('data-load-error','true');if (form.isConnected) form.querySelector('[role=alert]').textContent = error.message; else U.toast(error.message); }

    finally { button.disabled = false; }

  };

  if(awsMode){const form=$('#api-connect');form.hidden=true;$('#field-detail .eyebrow').textContent='현장 연결';$('#field-detail h2').textContent='';form.onsubmit({preventDefault(){},currentTarget:form,submitter:form.querySelector('button')});}

  async function loadSchedules() {

    const current=++generation;++homeRequest;homeLoading=false;clearHome();if(!awsMode)site=FieldAPI.pickSite(sites,$('#api-site').value);chatChanged();

    $('.field-layout').setAttribute('aria-busy','false');$('#field-load-status')?.remove();

    scheduleOrigins.clear();

    $('.field-brand').href=scopedLink('02-field-submission.html',{mode:awsMode ? 'aws' : 'api'});

    if (awsMode) $('.field-header > a:last-of-type').href='/login';

    $('#field-tasks').innerHTML='<p class="field-note">공정표를 불러오는 중…</p>';

    $('.field-title h1').textContent=displayName(site);

    const rows = await api.schedules(site.code);if(current!==generation)return;

    for (const row of rows) {

      if ('first_task_start' in row) scheduleOrigins.set(scheduleKey(row.id), row.first_task_start ? FieldAPI.monday(row.first_task_start) : null);

    }

    if(!awsMode)$('#api-schedule').innerHTML=rows.map(r=>'<option value="'+r.id+'">'+esc(r.version)+'</option>').join('');

    if (!rows.length) { document.body.classList.add('field-report-open');$('#field-detail').innerHTML = '<h2>'+esc(site.name)+'</h2><p class="field-note">연결된 공정표가 없습니다.</p>'; return; }

    schedule=awsMode?FieldAPI.pickSchedule(rows,assignment.schedule_id):$('#api-schedule').value;

    selectedWeek = initialWeek;

    await loadHome();

  }

  function loadStatus(message,retry=false) {

    let region=$('#field-load-status');if(!region){region=document.createElement('p');region.id='field-load-status';region.className='field-note';region.setAttribute('role','status');region.setAttribute('aria-live','polite');$('.field-title').insertAdjacentElement('afterend',region)}

    region.innerHTML=esc(message)+(retry?' <button type="button" id="api-retry">다시 불러오기</button>':'');

    if(retry)$('#api-retry').onclick=loadHome;

  }

  function clearHome() {



    clearEvidence();preload.cancel();home=null;homeContext=null;selectedTask=null;reportDirty=()=>false;

    if(photoUrl)URL.revokeObjectURL(photoUrl);photoUrl=null;

    $('#field-report-feedback')?.remove();$('#field-notifications')?.remove();

    $('#field-tasks').innerHTML='';$('#field-stats').innerHTML='';$('#task-count').textContent='';$('.field-week').innerHTML='';

    $('.field-title .eyebrow').textContent='';

    $('#field-detail').innerHTML='<div class="field-empty"><h2>보고할 작업을 선택하세요</h2></div>';

    document.body.classList.remove('field-report-open');document.body.dataset.ready='false';document.body.dataset.entryReady='false';chatChanged();

    syncWeekDisplay();
  }

  async function checkHomeSession() {

    if(!awsMode)return;

    const response=await fetch('/session',{cache:'no-store',credentials:'same-origin'});

    if(!response.ok)throw Object.assign(Error('로그인 상태를 확인하고 다시 연결해 주세요.'),{status:response.status});

    const latest=await response.json();

    if(latest.status!=='approved'||latest.needs_relogin||['username','csrf','role','site_code','schedule_id'].some(key=>latest[key]!==assignment[key]))throw Object.assign(Error('로그인 계정 또는 배정이 변경되었습니다. 다시 로그인해 주세요.'),{status:403});

  }

  async function loadHome() {

    const request=++homeRequest;let current=generation;

    if(!awsMode)schedule=$('#api-schedule').value;

    const code=site.code,scheduleId=schedule,requestedWeek=selectedWeek;

    const active=()=>request===homeRequest&&current===generation&&site.code===code&&schedule===scheduleId;

    const retained=!!home&&homeContext?.api===api&&homeContext.code===code&&homeContext.schedule===scheduleId;

    const keepDraft=()=>retained&&home&&reportDirty()&&FieldAPI.weekStart(currentOrigin()||home.period_start,requestedWeek)!==home.period_start;

    const restoreDraft=()=>{selectedWeek=FieldAPI.weekNumber(home.period_start,currentOrigin()||home.period_start);$('#api-week').value=home.period_start;loadStatus('작성 중인 보고를 유지했습니다. 작업 목록으로 돌아간 뒤 조회 주차를 변경해 주세요.');};

    try {

      if(!retained){++generation;current=generation;clearHome()}

      document.body.removeAttribute('data-load-error');

      homeLoading=true;$('.field-layout').setAttribute('aria-busy','true');

      syncWeekDisplay();
      loadStatus('제'+requestedWeek+'주 작업을 불러오는 중…'+(retained?' 현재 화면은 조회가 끝날 때까지 유지됩니다.':''));

      await checkHomeSession();if(!active())return;

      if(keepDraft()){restoreDraft();return}

      if(awsMode)api.invalidate();

      const origin = await scheduleOriginFor(scheduleId); if(!active())return;

      if (!origin) throw Error('공정표 작업 날짜가 없어 주차를 선택할 수 없습니다.');

      const rows=await FieldAPI.allTasks(api,code,scheduleId,{active});if(!rows||!active())return;

      const choices = FieldAPI.weekChoices(origin, rows, requestedWeek),start=FieldAPI.weekStart(origin, requestedWeek);

      const loaded = await api.fieldHome(code,scheduleId,start);if(!active())return;

      if(loaded.period_start!==start)throw Error('조회 주차가 일치하지 않습니다. 다시 불러와 주세요.');

      if(keepDraft()){restoreDraft();return}

      const preserveDetail=retained&&home.period_start===loaded.period_start&&!!selectedTask;

      if(!preserveDetail){clearEvidence();preload.cancel();selectedTask=null;reportDirty=()=>false;if(photoUrl)URL.revokeObjectURL(photoUrl);photoUrl=null;++generation;current=generation;$('#field-detail').innerHTML='<div class="field-empty"><h2>보고할 작업을 선택하세요</h2></div>';document.body.classList.remove('field-report-open')}



      home=FieldAPI.fieldWork(loaded,rows.items);homeContext={api,code,schedule:scheduleId};

      $('#field-report-feedback')?.remove();

      $('#api-week').innerHTML = choices.map(item=>'<option value="'+item.start+'">'+item.label+'</option>').join('');

      $('#api-week').value = start;document.body.dataset.entryReady='false';

      FieldAPI.prepareEntryPhotos(taskPhotos,code,home.tasks,{active}).then(result=>{

        if(!result||!active())return;

        document.body.dataset.entryPreviewsRequested=String(result.requested);document.body.dataset.entryPreviewsReady=String(result.ready);

        document.body.dataset.entryReady='true';

      }).catch(()=>{if(active())document.body.dataset.entryReady='true';});

      const weekNumber = FieldAPI.weekNumber(home.period_start, origin || home.period_start); selectedWeek=weekNumber;

      const url=new URL(location.href);url.searchParams.set('week',String(weekNumber));history.replaceState(null,'',url);
      if(awsMode)liveActions=AWSActions({api,session:{schedule_id:schedule},site,refresh:loadHome,onError:e=>U.toast(e.message),actor:'field',week:()=>currentWeek()});

      $('.field-title h1').textContent = displayName(site);

      $('.field-title .eyebrow').textContent = String(site.code || '').toUpperCase() + ' · FIELD';

      renderFieldStats();renderNotifications(false);renderList(activeFilter);

      document.body.dataset.ready='true';$('#field-load-status')?.remove();chatChanged();if(awsMode)liveActions?.notice?.($('.field-title'));

      loadReportFeedback();

    } catch (error) {

      if(!active())return;

      if(error.status===401||error.status===403){++generation;current=generation;api.invalidate?.();clearHome();}

      else if(retained){selectedWeek=FieldAPI.weekNumber(home.period_start,currentOrigin()||home.period_start);$('#api-week').value=home.period_start;}

      document.body.setAttribute('data-load-error','true');

      loadStatus((home?'현재 화면을 유지했습니다. ':'작업을 불러오지 못했습니다. ')+error.message,true);

      $('#api-retry').onclick=()=>{selectedWeek=requestedWeek;loadHome();};

    } finally {if(request===homeRequest){homeLoading=false;$('.field-layout').setAttribute('aria-busy','false');syncWeekDisplay();}}

  }

  function renderFieldStats(){

    const view=syncWeekDisplay();
    $('#field-stats').innerHTML=[[view.todoLabel,home.counts.total],['내 확인 필요',home.counts.needs_field_action],['보고 완료',home.tasks.filter(FieldAPI.reported).length]].map(([label,n],index)=>'<div><span'+(index===0?' data-no-translate="true"':'')+'>'+esc(label)+'</span><strong>'+n+'<small>개</small></strong></div>').join('');

  }

  function renderNotifications(notify){

    let region=$('#field-notifications');if(!region){region=document.createElement('section');region.id='field-notifications';region.className='field-notifications';region.setAttribute('aria-label','본사 알림');$('.field-title').insertAdjacentElement('afterend',region)}

    const notices=FieldAPI.rejectionNotifications(home.tasks),previous=region.querySelector('details'),open=previous?previous.open:true;

    const added=notices.filter(item=>!seenRejections.has(item.id));notices.forEach(item=>seenRejections.add(item.id));

    region.innerHTML=notices.length?'<details'+(open?' open':'')+'><summary><strong>본사 반려 '+notices.length+'건</strong><span>보완 후 다시 제출해 주세요.</span></summary><p class="field-note">반려된 작업은 원래 일정을 유지한 채 이번 주 할 일로 다시 표시됩니다.</p><div class="field-notification-list">'+notices.map(n=>'<button type="button" class="field-notification" data-rejected-task="'+esc(n.task_id)+'"><strong>ID '+esc(n.source_task_id||'—')+' · '+esc(n.task_name)+'</strong><span>'+esc(n.body)+'</span><small>'+(n.occurred_at?esc(evidenceDate(n.occurred_at))+' · ':'')+(n.carryover?'이월 보완 · ':'')+'보완 후 재제출 →</small></button>').join('')+'</div></details>':'<p class="field-notification-empty">본사 알림 · 확인할 반려 알림이 없습니다.</p>';

    region.querySelectorAll('[data-rejected-task]').forEach(button=>button.onclick=()=>openTask(button.dataset.rejectedTask));

    if(notify&&added.length)U.toast('새 반려 알림 '+added.length+'건 · 보완 후 다시 제출해 주세요.');

  }

  async function loadReportFeedback(){

    if(site?.role!=='field'||!home)return;

    const request=++reportFeedbackRequest,current=generation,code=site.code,scheduleId=schedule,start=home.period_start;

    const active=()=>request===reportFeedbackRequest&&current===generation&&site?.role==='field'&&site.code===code&&schedule===scheduleId&&home?.period_start===start;

    try{

      const query=new URLSearchParams({week_start:start,limit:'20'});

      const data=await api.request(api.schedule(code,scheduleId)+'/reports?'+query);

      if(!active())return;

      const latest=data.items.filter(row=>row.schedule_id===scheduleId&&row.period_start===start)

        .sort((a,b)=>b.revision-a.revision)[0];

      let region=$('#field-report-feedback');

      if(latest?.decision_outcome!=='reject'){region?.remove();return;}

      if(!region){

        region=document.createElement('section');region.id='field-report-feedback';region.className='field-notifications';

        region.setAttribute('aria-label','보고서 반려 · 본사 요청');region.setAttribute('aria-live','polite');

        $('.field-title').insertAdjacentElement('afterend',region);

      }

      const decided=latest.decided_at?' · '+esc(evidenceDate(latest.decided_at)):'';

      const reason=esc(latest.decision_reason||'기록된 반려 사유가 없습니다.');

      const content='<p class="field-notification-empty"><strong>보고서 반려 · 본사 요청</strong> · 개정 '+esc(latest.revision)+decided+'</p>'

        +'<p class="field-note" style="overflow-wrap:anywhere;white-space:pre-line">'+reason+'</p>'

        +'<p class="field-note">관련 작업을 열어 보완한 사진을 직접 다시 제출해 주세요.</p>';

      if(region.innerHTML!==content)region.innerHTML=content;

    }catch(error){

      if(active()&&(error.status===401||error.status===403))$('#field-report-feedback')?.remove();

    }

  }

  async function refreshNotifications(){

    if(window.AlohaPunchIntegration?.isOpen?.())return;

    if(!awsMode||!api||!home||homeLoading||document.body.dataset.ready!=='true'||document.hidden||refreshingNotifications)return;

    refreshingNotifications=true;const current=generation,request=homeRequest,code=site.code,scheduleId=schedule,start=home.period_start;

    const active=()=>current===generation&&request===homeRequest&&code===site.code&&scheduleId===schedule;

    try{

      await checkHomeSession();if(!active())return;

      api.invalidate();loadReportFeedback();const rows=await FieldAPI.allTasks(api,code,scheduleId,{active});

      if(!rows||!active())return;

      const weekly=await api.fieldHome(code,scheduleId,start);

      if(!active())return;



      home=FieldAPI.fieldWork(weekly,rows.items);renderNotifications(true);

      renderFieldStats();renderList(activeFilter);

    }catch(error){if(active()&&(error.status===401||error.status===403)){++generation;++homeRequest;homeLoading=false;api.invalidate?.();clearHome();$('.field-layout').setAttribute('aria-busy','false');loadStatus('로그인 계정 또는 조회 권한이 변경되었습니다. 다시 로그인해 주세요.');}}

    finally{refreshingNotifications=false;}

  }

  function renderList(filter) {

    window.AlohaPunchIntegration?.renderPanels();

    activeFilter=filter;

    const reportNeeded = new Set((home.report_readiness?.tasks||[]).filter(t=>t.needs_manager_photo).map(t=>t.task_id));

    const items = FieldAPI.taskList(home.tasks,filter,reportNeeded);

    $('#task-count').textContent = items.length+'개';

    const priority=FieldAPI.taskPriority;

    items.sort((a,b)=>priority(a)-priority(b));

    $('#field-tasks').innerHTML=items.map(t=>'<button class="field-task" data-api-task="'+esc(t.id)+'"><div class="task-meta"><span class="task-id">ID '+esc(t.source_task_id||'—')+'</span><span class="review-source-chip '+AWSView.source(t)+'">'+(AWSView.source(t)==='ai'?'AI 관측':'현장 증빙')+'</span></div><h3>'+esc(t.task_name)+'</h3><div class="task-bottom"><span class="task-date">'+esc((t.planned_start||'').slice(5).replace('-','.'))+' – '+esc((t.planned_finish||'').slice(5).replace('-','.'))+'</span><span class="field-pill '+(t.status==='confirmed'?'done':priority(t)===0?'amber':priority(t)===1?'green':t.processing_route==='ai'?'ai':'muted')+'">'+esc(labels[t.status]||t.status)+'</span></div>'+(t.field_carryover?'<p class="field-carryover">이월 보완</p>':'')+'<footer><b>'+(AWSView.source(t)==='ai'&&t.status!=='confirmed'?'AI 관측 보기 →':t.status==='confirmed'?'완료 후 재보고 →':t.status==='rejected'?'보완 후 재제출 →':t.latest_submission?'보낸 내용 보기 →':'보고하기 →')+'</b></footer></button>').join('')||'<p class="field-note">해당하는 작업이 없습니다.</p>';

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

      let photo, uploaded, uploadId, preparedSubmission=null, submissionId = crypto.randomUUID(), photoVersion = 0, submitting = false, committed = false;

      const periodStart = home.period_start;

      document.body.classList.add('field-report-open');

      const handoff = task.handoffs[0], last = task.latest_submission;

      const aiObserving = AWSView.source(task)==='ai'&&task.status!=='confirmed';

      $('#field-detail').innerHTML = '<button type="button" id="field-back" data-no-translate="true">← '+esc(FieldAPI.weekView(home,currentOrigin()||home.period_start,null,weekLocale()).backLabel)+'</button><div class="field-detail-heading"><div><p class="eyebrow">WORK REPORT · ID '+esc(task.source_task_id||'—')+'</p><h2>'+esc(task.task_name)+'</h2></div><span class="field-pill">'+esc(labels[task.status])+'</span></div><p class="field-meta">계획 '+esc(task.planned_start)+' — '+esc(task.planned_finish)+'</p>'+

        (handoff?'<div class="field-handoff"><strong>AI 분석 확인 요청 · 현장 보완 필요</strong><b>'+esc(handoff.details.target_key)+'</b><p>'+esc(handoff.body)+'</p>'+(handoff.details.photo_file_id?'<button type="button" class="field-evidence-open" data-evidence-file="'+esc(handoff.details.photo_file_id)+'" aria-label="반려된 AI 원본 사진 크게 보기"><img data-evidence-thumb="'+esc(handoff.details.photo_file_id)+'" alt="반려된 AI 원본 사진"><span class="field-evidence-status">미리보기 불러오는 중…</span></button>':'')+'</div>':'')+

        (task.status==='rejected'?'<div class="field-rejection"><strong>반려 사유</strong><p>'+esc(FieldAPI.rejectionNotifications([task])[0].body)+'</p><small>보완 후 다시 제출해 주세요.</small></div>':'')+

        '<div class="field-last"><span>'+(last?'최근 보고 '+esc(last.details.progress_percent)+'%':'아직 제출한 보고가 없습니다.')+'</span><button type="button" id="api-history">사진·검토 이력 ↗</button></div>'+

        (last?'<section class="field-submitted"><h3>최근 제출 사진</h3>'+FieldAPI.renderPhotoEvidence(last,esc,evidenceDate)+'</section>':'')+

        (aiObserving?'<section class="field-note" role="status"><strong>AI 관측 중</strong><p>AI 관측 결과는 본사에서 검토합니다. 반려되어 현장 보완이 요청되면 사진 증빙을 제출할 수 있습니다.</p></section>':'<form id="api-report"><div class="field-label"><label for="api-photo">01 사진 증빙</label></div><div class="field-photo"><img id="api-preview" alt="제출할 사진" hidden><div id="photo-empty"><span>＋</span><strong>작업 상태를 촬영해 주세요</strong></div></div><div class="field-photo-actions"><label class="field-upload" for="api-photo">사진 촬영 · 선택<input id="api-photo" type="file" accept="image/jpeg,image/png,image/webp" capture="environment"></label></div><label class="api-captured">촬영 시각 · 기기 시간<input type="datetime-local" id="api-captured" required></label><div class="field-label"><label for="progress">02 작업 진행률</label><span>작업 전체 기준 · 기본 100%</span></div><div class="field-progress"><input id="progress" type="number" min="0" max="100" step="any" inputmode="decimal" value="100" required><span>%</span><strong id="progress-label">설치 완료 보고</strong></div><div class="field-quick">'+[0,25,50,75,100].map(n=>'<button type="button" data-percent="'+n+'" aria-pressed="'+(n===100)+'">'+n+'%</button>').join('')+'</div><div class="field-label"><label for="reason">03 작업 내용 · 남은 작업</label><span id="reason-hint">선택</span></div><textarea id="reason" rows="3" maxlength="4000"></textarea><p class="field-error" role="alert"></p><button class="field-send" id="api-send">100% 완료 확인 요청 보내기</button><p class="field-note">100% 보고는 본사 확인 후 완료 처리됩니다.</p></form>');

      bindEvidence($('#field-detail'),taskPhotos,code);

      $('#field-back').onclick = () => { clearEvidence();selectedTask=null;reportDirty=()=>false;renderFieldStats();renderList(activeFilter); document.body.classList.remove('field-report-open'); };

      if(!aiObserving){const changeButton=document.createElement('button');changeButton.type='button';changeButton.className='field-change-button';changeButton.textContent='필요하면 일정·작업 조정 요청';changeButton.onclick=()=>composeChange(code,scheduleId,task);$('#api-report').append(changeButton);}

      if(!aiObserving){const local = new Date(); local.setMinutes(local.getMinutes()-local.getTimezoneOffset()); $('#api-captured').value = local.toISOString().slice(0,16);}

      $('#api-history')?.addEventListener('click', async () => {

        const previews=ProjectPhotoLoader.create({api});let alive=true;

        const dialog=U.dialog('사진·검토 이력','<p role="status">이전 제출 사진과 검토 이력을 불러오는 중…</p>',{onClose:()=>{alive=false;previews.dispose();closeEvidence=null;}});closeEvidence=dialog.close;

        const active=()=>alive&&dialog.el.isConnected&&current===generation&&selectedTask===id&&version===evidenceVersion;

        try {

          const rows=await FieldAPI.history(api,code,scheduleId,id,{active});if(!rows||!active())return;

          const historyRows=AWSView.timelineRows(rows.items,rows.items.length),eventNames={submission:'현장 제출',resubmission:'현장 재제출',review_accept:'증빙·관측 수락',review_reject:'반려',completion_confirm:'완료 확인',schedule_apply:'승인 일정 적용',request_submit:'변경 요청',request_accept:'요청 수락',request_reject:'요청 반려'};

          const historyDate=value=>{if(!value)return '—';try{return new Intl.DateTimeFormat('ko-KR',{timeZone:site.timezone,dateStyle:'medium',timeStyle:'short'}).format(new Date(value))}catch{return value}};

          dialog.el.querySelector('.dialog-content').innerHTML='<p class="history-order">시간순 · 과거 → 최근 · 위에서 아래로</p>'+(historyRows.length?'<ol class="task-timeline chronological">'+historyRows.map(row=>{const e=row.event;return '<li class="history-event-'+esc(e.event_type)+'"><i aria-hidden="true">'+String(row.position).padStart(2,'0')+'</i><div class="history-entry"><div class="history-entry-top"><time datetime="'+esc(row.display_at)+'">'+esc(historyDate(row.display_at))+'</time>'+(row.demo_time?'<span class="history-time-kind">시연 일시</span>':'')+'</div><b>'+esc(row.label||eventNames[e.event_type]||e.event_type)+'</b>'+(e.body?'<p>'+esc(e.body)+'</p>':'')+FieldAPI.renderPhotoEvidence({...e,body:''},esc,evidenceDate)+(row.demo_time?'<details class="history-recorded"><summary>실제 기록 시각</summary><time datetime="'+esc(row.recorded_at)+'">'+esc(historyDate(row.recorded_at))+'</time></details>':'')+'</div></li>'}).join('')+'</ol>':'<p class="field-note">아직 작업·검토 이력이 없습니다.</p>');

          bindEvidence(dialog.el,previews,code);

        }catch(error){if(active())dialog.el.querySelector('[role=status]').textContent=error.message;}

      });

      if(aiObserving){reportDirty=()=>false;return;}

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

      const captured=$('#api-captured').value;

      reportDirty=()=>active()&&!committed&&(submitting||!!photo||!!$('#api-photo').files?.length||progress.valueAsNumber!==100||!!$('#reason').value||$('#api-captured').value!==captured);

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

        if (!active() || !canSubmit || !photo || submitting || committed) return;

        submitting = true;

        const controls = Array.from(form.elements).filter(control => !control.disabled);

        for (const control of controls) control.disabled = true;

        try {

          const payload = {id:submissionId, progress_percent:progress.valueAsNumber, reporting_week_start:periodStart,

            captured_at:new Date($('#api-captured').value).toISOString(), body:$('#reason').value, observation_id:handoff?.observation_id||null};

          if(!preparedSubmission||preparedSubmission.id!==submissionId){

            api.invalidate();

            const currentTask=await api.taskDetail(code,scheduleId,id);

            if(!active())return;

            const check=FieldAPI.submissionCheck(currentTask,payload.progress_percent,window.AlohaI18n?.locale?.()||'ko');

            if(!(await confirmSubmission(check))){alert.textContent='전송을 취소했습니다. 입력한 내용은 유지됩니다.';return;}

            if(!active()||payload.id!==submissionId)return;

            preparedSubmission={...payload,...(check.confirmation?{confirmation:check.confirmation}:{})};

          }

          alert.textContent = '사진과 진행률을 보내는 중…';

          uploaded ||= await api.upload(code, photo, {id:uploadId});

          await api.submit(code,scheduleId,id,{...preparedSubmission,photo_file_ids:[uploaded.id]});

          committed = true;

          U.toast('사진과 진행률을 본사에 보냈습니다.');

          if (active()) {

            alert.textContent = '전송 완료 · 작업 목록을 갱신하고 있습니다.';

            for (const control of controls) control.disabled=false;

            send.disabled=true;

            try { await loadHome(); }

            catch(error) { if (active()) alert.textContent='전송은 완료됐습니다. 작업 목록으로 돌아가 새로고침해 주세요.'; }

          }

        } catch(error) { if(error.status===409){preparedSubmission=null;submissionId=crypto.randomUUID();}if (active()) alert.textContent=error.message; }

        finally { submitting=false; for (const control of controls) control.disabled=false; if(committed&&active())send.disabled=true; }

      };

      window.scrollTo({top:0,behavior:'smooth'});

    } catch(error) { U.toast(error.message); }

  }

  function confirmSubmission(check){

    if(!check.message)return Promise.resolve(true);

    return new Promise(resolve=>{

      const dialog=U.dialog(check.title,'<p class="submission-confirm-message">'+esc(check.message).replaceAll('\n','<br>')+'</p><div class="request-actions"><button type="button" class="secondary" data-submit-cancel>'+esc(check.cancelLabel)+'</button><button type="button" class="primary" data-submit-confirm>'+esc(check.acceptLabel)+'</button></div>',{onClose:()=>resolve(false)});

      dialog.el.querySelector('[data-submit-cancel]').onclick=dialog.close;

      dialog.el.querySelector('[data-submit-confirm]').onclick=()=>{resolve(true);dialog.close();};

    });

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

  notificationTimer=setInterval(refreshNotifications,30000);document.addEventListener('visibilitychange',refreshNotifications);window.addEventListener('focus',refreshNotifications);

  window.addEventListener('pagehide',event=>{clearInterval(notificationTimer);preload.cancel();if(!event.persisted){clearEvidence();taskPhotos?.dispose();if(photoUrl)URL.revokeObjectURL(photoUrl);}});

  window.addEventListener('pageshow',event=>{if(event.persisted&&api){notificationTimer=setInterval(refreshNotifications,30000);loadHome();}});

})();

