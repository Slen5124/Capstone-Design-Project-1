/* Small, side-effect-free photo routing helpers for the light daily-records projection. */
((root) => {
  const id = value => value === null || value === undefined || value === '' ? '' : String(value);
  const day = value => String(value || '').slice(0, 10);
  const inWeek = (item, start, end) => {
    const date = day(item?.observation_date || item?.date || item?.captured_at || item?.created_at);
    return !!date && (!start || date >= start) && (!end || date <= end);
  };
  const rejected = item => item?.review_state === 'rejected' || item?.display_phase === 'rejected' || item?.rejected === true;
  const photoId = item => {
    const direct = item?.photo_file_id;
    if (direct) return id(direct);
    const url = item?.recommendation_photo_download_url || item?.selected_photo_download_url || item?.photo_download_url;
    return url ? id(String(url).split('?')[0].split('/').at(-1)) : '';
  };
  const taskIds = item => {
    // Related/week/active IDs are schedule context, not evidence ownership.
    // Only an explicit primary/target mapping may supply a task thumbnail.
    const values = [item?.primary_task_id];
    for (const target of item?.targets || []) values.push(typeof target === 'string' ? target : target?.task_id);
    return new Set(values.map(id).filter(Boolean));
  };
  const sortDate = item => String(item?.captured_at || item?.observation_date || item?.date || item?.created_at || '');
  function usable(item, start, end) { return !!item && !rejected(item) && inWeek(item, start, end) && !!photoId(item); }
  function forTask(task, dailyItems, {start = '', end = ''} = {}) {
    const rejectedDaily = new Set((dailyItems || []).filter(item => rejected(item)).map(item => id(item.daily_record_id || item.daily_id || item.id)).filter(Boolean));
    for (const item of task?.observations || []) if (rejected(item)) rejectedDaily.add(id(item.daily_record_id || item.daily_id));
    const observations = (task?.observations || []).filter(item => item?.status === 'observed' && !rejected(item) &&
      !rejectedDaily.has(id(item.daily_record_id || item.daily_id)) && inWeek(item, start, end) && !!item.photo_file_id);
    observations.sort((a, b) => sortDate(a).localeCompare(sortDate(b)));
    if (observations.length) return id(observations.at(-1).photo_file_id);
    const taskId = id(task?.id || task?.task_id);
    const candidates = (dailyItems || []).filter(item => !rejectedDaily.has(id(item.daily_record_id || item.daily_id || item.id)) && usable(item, start, end) && taskIds(item).has(taskId));
    candidates.sort((a, b) => sortDate(a).localeCompare(sortDate(b)));
    return candidates.length ? photoId(candidates.at(-1)) : '';
  }
  function latest(dailyItems, {start = '', end = ''} = {}) {
    const candidates = (dailyItems || []).filter(item => usable(item, start, end));
    candidates.sort((a, b) => sortDate(a).localeCompare(sortDate(b)));
    const item = candidates.at(-1);
    return item ? {item, photoId: photoId(item), provisional: item.recommendation_is_provisional === true || item.display_phase === 'provisional'} : null;
  }
  // Processing/review state is shown in the review screen, not over the photo.
  function homeLabel() { return ''; }
  const model = {day, inWeek, rejected, photoId, taskIds, forTask, latest, homeLabel};
  if (typeof module !== 'undefined') module.exports = model;
  else root.AWSDailyPhoto = model;
})(typeof window === 'undefined' ? globalThis : window);

;
/* Live data bindings for the original FE templates; never replaces the page shell. */
(() => {
  const $=s=>document.querySelector(s),esc=window.ALOHA.esc,U=window.DemoUI,DailyPhoto=window.AWSDailyPhoto;
  const params=new URLSearchParams(location.search),path=location.pathname;
  const page=path.includes('00-site')?'gantt':path.includes('01-hq')?'review':path.includes('03-weekly')?'report':'home';
  const titles={home:'매장 공사 현황',gantt:'간트 일정',review:'작업별 검토',report:'주간 보고서'};
  const labels={planned:'자료 대기',ai_observing:'AI 관측 대기',field_confirmation_required:'현장 확인 필요',rejected:'반려 · 재제출 필요',confirmed:'완료 확인',accepted:'진행 보고 수락',review_pending:'증빙 검토 대기',completion_requested:'완료 확인 요청',observation_review_pending:'AI 관측 검토 대기',ai_observation_accepted:'AI 관측 수락'};
  const eventLabels={submission:'현장 제출',resubmission:'현장 재제출',review_accept:'증빙·관측 수락',review_reject:'반려',completion_confirm:'완료 확인',schedule_apply:'승인 일정 적용',request_submit:'변경 요청',request_accept:'요청 수락',request_reject:'요청 반려'};
  let api,session,site,sites=[],actions,week=Number(params.get('week')),tasks=[],all=[],material,requests=[],reports=[],dailyItems=[],dailyError='';
  if(!Number.isInteger(week)||week<1||week>52)week=AWSConnection.week();
  let selected=params.get('task'),full=false,scope=['week','completed','pending'].includes(params.get('scope'))?params.get('scope'):page==='review'?'pending':'week',analysisView='analysis',filter='all',generation=0,detailGeneration=0,detailPollTimer=null,reportPollTimer=null,creating=false,reportListCollapsed=true;
  let chosenSite=params.get('site')||'brea',chatReady=false;
  let storeGeneration=0,storeScope={ready:false,connected:true},loadedWeek;
  const storeViews=new Map();
  let activeSchedule,activeOrigin='2025-01-06';
  const chatChanged=()=>window.dispatchEvent(new Event('aloha:context-changed'));
  window.AWSChatContext=()=>page==='home'&&chosenSite!=='brea'?{...storeScope,selected:chosenSite,week}:{api,site,schedule:activeSchedule,role:site?.role||'hq',page:page==='gantt'?'schedule':page,mode:params.get('mode')||'aws',week,start:start(),selected:page==='home'?chosenSite:selected,ready:chatReady,connected:true,name:page==='home'?window.ALOHA_SITE_CATALOG.find(s=>s.id===chosenSite)?.name:site?siteTitle():''};
  const catalogue=()=>AWSStoreChat.catalogue(window.ALOHA_SITE_CATALOG,sites,session?.site_code).filter(s=>session?.role!=='field'||AWSStoreChat.match(s.id,sites,session.site_code)).map(s=>{const record=AWSStoreChat.match(s.id,sites,session?.site_code);return {...s,lifecycle_status:record?.lifecycle_status||'active',count:record?.pending_actions?.task_count??record?.pending_actions?.total??0,pendingBreakdown:record?.pending_actions?.breakdown,actionsKnown:record?.pending_actions!=null}});
  let photos, photoScope=0, closePhoto=null;
  const day=86400000;
  const iso=n=>new Date(n).toISOString().slice(0,10),weekStart=n=>iso(Date.parse(activeOrigin)+(n-1)*7*day),start=()=>weekStart(week),finish=()=>iso(Date.parse(start())+6*day);
  const short=d=>String(d||'').slice(5).replace('-','.'),name=s=>s.code==='brea-weekly-test-20261109'?'브레아 · 테스트':s.name;
  const link=(file,task,store=chosenSite)=>{
    if(session?.role==='field'){
      if(['index.html','01-hq-review.html'].includes(file))file='02-field-submission.html';
      if(!sites.some(s=>s.code===store))store=site?.code||session.site_code;
    }
    return file+'?mode='+(file.startsWith('03-')?'api':'aws')+'&week='+week+'&site='+encodeURIComponent(store)+(task?'&task='+encodeURIComponent(task):'');
  };
  function reportReviewLink(){return link('01-hq-review.html')+(session?.role==='field'?'':'&scope=completed#completed-week-'+week)}
  function completedWeek(task){
    const date=String(task.planned_finish||'').slice(0,10),value=Date.parse(date),origin=Date.parse(activeOrigin);
    const number=Math.floor((value-origin)/(7*day))+1;
    return Number.isFinite(value)&&Number.isInteger(number)&&number>0?number:null;
  }
  function completedGroups(rows,card){
    const groups=new Map([[week,[]]]);
    for(const task of rows){const number=completedWeek(task);if(!groups.has(number))groups.set(number,[]);groups.get(number).push(task)}
    return '<p class="completed-week-note">'+reportText('계획 종료 주차별','Grouped by planned finish week')+'</p>'+[...groups].sort(([a],[b])=>(a??Infinity)-(b??Infinity)).map(([number,items])=>'<section class="completed-week-group'+(number===week?' is-focused':'')+'" data-completed-week="'+(number??'unknown')+'" id="completed-week-'+(number??'unknown')+'"><h3 class="completed-week-title"><span>'+(number?'W'+number:reportText('주차 미지정','Unassigned week'))+'</span>'+(number?'<small>'+short(weekStart(number))+' – '+short(iso(Date.parse(weekStart(number))+6*day))+'</small>':'')+'</h3>'+ (items.length?items.map(card).join(''):'<p class="review-empty">'+reportText('이 주차에 해당하는 처리 이력이 없습니다.','No processed task history for this week.')+'</p>')+'</section>').join('');
  }
  function focusCompletedWeek(){
    const list=$('#task-list'),chosen=selected&&[...list.querySelectorAll('[data-task]')].find(row=>row.dataset.task===selected);
    const group=chosen?.closest('.completed-week-group')||list.querySelector('[data-completed-week="'+week+'"]');
    if(group)list.scrollTop+=group.getBoundingClientRect().top-list.getBoundingClientRect().top;
  }
  const tone=t=>pending(t)?'request':t.status==='confirmed'?'confirmed':t.status==='rejected'?'amber':'neutral';
  const tag=t=>'<span class="tag group-'+AWSView.group(t,requests)+'">'+esc(AWSView.status(t,requests))+'</span>';
  const sourceChip=t=>'<span class="review-source-chip '+AWSView.source(t)+'">'+(AWSView.source(t)==='ai'?'AI 관측':'현장 증빙')+'</span>';
  const siteTitle=()=>site.code==='brea-weekly-test-20261109'?'브레아 매장':((catalogue().find(s=>s.id===chosenSite)?.name||site.name).replace(/ 매장$/,'')+' 매장');
  const weekCount=()=>Math.max(week,Math.floor((Date.parse(all.map(t=>t.planned_finish).sort().at(-1)||start())-Date.parse(activeOrigin))/(7*day))+1);
  const pending=t=>AlohaTaskSummary.pending(t,requests);
  const preload=AlohaTaskPreload.create();
  const detailWeek=()=>['completed','pending','all'].includes(scope)?'':start();
  const preloadTask=t=>Promise.all([api.taskDetail(site.code,activeSchedule,t.id,detailWeek()),api.history(site.code,activeSchedule,t.id),...(page==='review'&&t.processing_route==='ai'?[api.reportInput(site.code,activeSchedule,start()),api.dailyRecords(site.code,{schedule_id:activeSchedule,date_from:scope!=='week'?(t.planned_start||start()):start(),date_to:scope!=='week'?(t.planned_finish||finish()):finish(),task_id:t.id,limit:31})]:[])]);
  function warmTasks(rows){photos?.warm(site.code,rows.map(photoFor));preload.run(rows,preloadTask)}
  function warmHomePhotos(){const c=chosenSite==='brea'?{code:site.code,rows:tasks,daily:dailyItems,start:start(),end:finish()}:{code:storeScope.site?.code,rows:storeScope.tasks||[],daily:storeScope.dailyItems||[],start:storeScope.start,end:storeScope.end};if(c.code)photos?.warm(c.code,c.rows.map(t=>t.latest_submission?.files?.[0]?.id||DailyPhoto.forTask(t,c.daily,c)))}
  function homeHint(rows,weekly,changes=requests){const n=AlohaTaskSummary.summarize(rows,changes);return '<span>이번 주 '+weekly.length+'개 작업</span><span>지금까지 진행 '+n.progressed+'개 · 완료 확인 '+n.confirmed+'개</span><a href="'+link('01-hq-review.html')+'&scope=pending">확인 필요 '+n.pending+'개 →</a>'}
  function state(message,error=false){const e=$('#live-state');if(e){e.textContent=message;e.dataset.error=String(error)}}
  const error=e=>{state(e.message||String(e),true);U.toast(e.message||String(e))};
  function stamp(value){if(!value)return '—';try{return new Intl.DateTimeFormat('ko-KR',{timeZone:site.timezone,dateStyle:'medium',timeStyle:'short'}).format(new Date(value))}catch{return value}}
  function resetPhotos() {
    closePhoto?.();
    photos?.reset(++photoScope);
  }
  function fileURL(id, siteCode=site.code) {
    return photos.url(siteCode,id,{original:true});
  }
  function openPhoto(id, siteCode, title) {
    const detailPhotos=ProjectPhotoLoader.create({api});
    const dialog=U.dialog(title||'현장 사진','<p role="status">원본 사진을 불러오는 중…</p><div class="photo-original-frame" data-media-state="loading"><img class="photo-original" alt="'+esc(title||'현장 사진')+'" hidden></div>',{
      wide:true,onClose:()=>{detailPhotos.dispose();closePhoto=null;}
    });
    closePhoto=dialog.close;
    detailPhotos.url(siteCode,id,{original:true}).then(url=>{
      if(!dialog.el.isConnected)return;
      const img=dialog.el.querySelector('.photo-original');
      img.onload=()=>{if(dialog.el.isConnected)dialog.el.querySelector('[role=status]')?.remove()};
      img.onerror=()=>{if(dialog.el.isConnected)dialog.el.querySelector('[role=status]').textContent=window.AlohaI18n?.locale().startsWith('en')?'Unable to load photo. Close and reopen to retry.':'사진을 불러오지 못했습니다. 닫고 다시 열어 주세요.'};
      img.src=url;img.hidden=false;
    }).catch(error=>{
      if(error.name!=='AbortError'&&dialog.el.isConnected){dialog.el.querySelector('.photo-original').dispatchEvent(new Event('error'));dialog.el.querySelector('[role=status]').textContent=window.AlohaI18n?.locale().startsWith('en')?'Unable to load photo. Close and reopen to retry.':'사진을 불러오지 못했습니다. 닫고 다시 열어 주세요.';}
    });
  }
  function image(id,img,siteCode=site.code) {
    if (!id) return;
    if(img.parentElement?.matches('figure.photo,.evidence-strip')){
      const frame=document.createElement('div'),message=document.createElement('span');
      frame.className='photo-frame';frame.dataset.state='loading';message.className='photo-load-error';message.hidden=true;message.setAttribute('role','status');
      img.before(frame);frame.append(img,message);
      img.addEventListener('load',()=>{frame.dataset.state='ready';message.hidden=true});
      img.addEventListener('error',()=>{frame.dataset.state='error';message.textContent=window.AlohaI18n?.locale().startsWith('en')?'Unable to load photo':'사진을 불러오지 못했습니다';message.hidden=false});
    }else if(img.parentElement?.classList.contains('photo-frame')){
      img.parentElement.dataset.state='loading';img.parentElement.querySelector('.photo-load-error').hidden=true;
    }
    photos.bind(img,{site:siteCode,id,scope:photoScope});
    if (img.closest('button,a')) return;
    img.tabIndex=0;img.setAttribute('role','button');
    img.setAttribute('aria-label',(img.alt||'현장 사진')+' · 크게 보기');
    img.classList.add('photo-expand');
    img.onclick=()=>openPhoto(id,siteCode,img.alt);
    img.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openPhoto(id,siteCode,img.alt);}};
  }
  function images(root=document){root.querySelectorAll('img[data-file]').forEach(img=>image(img.dataset.file,img))}
  const figure=(id,title,date='')=>'<figure class="photo"><img data-file="'+esc(id)+'" alt="'+esc(title)+'"><figcaption><strong>'+esc(title)+'</strong><span>'+esc(date)+'</span></figcaption></figure>';
  const dailyId=d=>d?.daily_record_id||d?.daily_id||d?.id;
  const dailyCandidateId=d=>d?.candidate_id||d?.recommendation_candidate_id||d?.selected_candidate_id;
  const dailyReviewState=d=>d?.review_state==='rejected'?'rejected':d?.review_state==='auto_valid'?'auto_valid':'not_reviewed';
  const dailyReviewLabel=s=>s==='rejected'?'반려 · 집계 제외':s==='auto_valid'?'자동 유효':'검토 전';
  const dailyPercent=value=>{
    if(value===null||value===undefined||value==='')return '—';
    const n=Number(value);if(!Number.isFinite(n))return '—';
    return (Math.abs(n)<=1?n*100:n).toFixed(2)+'%';
  };
  const dailySurfaceRows=d=>{
    const source=d?.surface_measurements||{};
    const rows=Array.isArray(source)?source.reduce((out,x)=>{const key=x.surface||x.surface_key||x.target_key;if(key)out[key]=x;return out},{}):source;
    const effective=d?.effective_installed_fraction;
    return ['wall','ceiling','floor'].map(key=>{
      const value=rows?.[key]||{};
      const original=value.original_installed_fraction??value.raw_installed_fraction??value.installed_fraction??value.installed_percent;
      const effectiveValue=value.effective_installed_fraction??value.effective_installed_percent??(effective&&typeof effective==='object'?effective[key]:effective);
      const status=value.status||value.state||(effectiveValue==null?'held':'valid');
      const held=status==='held'||status==='unsupported'||value.held===true;
      const rawScope=value.measurement_scope||value.scope||d.measurement_scope;
      const scope=rawScope==='semantic_detected_surface_union'?'사진에서 감지된 표면':'측정 범위 확인 중';
      const reasons=Array.isArray(value.reasons)?value.reasons:(value.reason?[value.reason]:[]);
      return {key,original,effective:dailyReviewState(d)==='rejected'?null:effectiveValue,status,held,scope,reasons,overlayFileId:value.overlay_file_id};
    });
  };
  const dailyContextRows=d=>d?.related_task_context||d?.related_tasks||d?.related_task_ids||[];
  const dailyObservationRows=d=>d?.activity_observations||d?.task_observations||d?.observations||[];
  const dailyContextText=x=>!x?'연결 작업':typeof x==='string'?x:(x.task_name||x.name||x.id||x.task_id||'연결 작업');
  const dailyObservationText=x=>!x?'작업 관측':typeof x==='string'?x:(x.task_name||x.name||x.task_id||'작업 관측');
  const canReviewDaily=()=>['hq','admin'].includes(site?.role)||site?.abilities?.daily_record_review===true||site?.permissions?.includes?.('daily_record_review');
  function visionDailyPanel(items,loadError='',surfaceType=''){
    if(loadError)return '<section class="vision-daily"><h3>AI 일일 분석</h3><p role="status">'+esc(loadError)+'</p></section>';
    if(!items.length)return '<section class="vision-daily"><h3>AI 일일 분석</h3><p>선택한 주차에 등록된 사진이 없습니다.</p></section>';
    return '<section class="vision-daily"><h3>AI 일일 분석 · 날짜별 대표</h3>'+items.map(d=>{
      const state=dailyReviewState(d),phase=d.display_phase;
      const official=d.selected_candidate_is_official===true&&phase==='official'&&state!=='rejected';
      const phaseLabel=official?'AI 분석':phase==='recommendation'?'AI 추천 · 정확도 승인 대기':phase==='no_representative'?'대표 없음':phase==='provisional'?(d.recommendation_is_provisional?'임시 추천 · 처리 중':'사진 접수·분석 중'):'처리 대기';
      const label=official?phaseLabel:state==='not_reviewed'?phaseLabel:phaseLabel+' · '+dailyReviewLabel(state);
      const photoUrl=d.selected_photo_download_url||d.recommendation_photo_download_url,fileId=photoUrl?.split('?')[0].split('/').at(-1);
      const surfaces=d.surface_measurements?dailySurfaceRows(d).filter(x=>!surfaceType||x.key===surfaceType):[];
      const valid=x=>official&&!x.held&&Number.isFinite(x.effective)&&x.effective>=0&&x.effective<=1;
      const overlays=[...new Set(surfaces.filter(x=>valid(x)&&x.overlayFileId).map(x=>x.overlayFileId))];
      const photos=(fileId?figure(fileId,'분석 원본 사진',d.captured_at?stamp(d.captured_at):''):'<p class="review-no-photo">대표 사진 없음</p>')+overlays.map(id=>figure(id,'AI 분석 오버레이',d.observation_date)).join('');
      const surfaceMetrics=surfaces.length?'<div class="vision-surfaces">'+surfaces.map(x=>'<div class="vision-surface"><div class="vision-surface-heading"><strong>'+esc({wall:'벽',ceiling:'천장',floor:'바닥'}[x.key])+'</strong><span class="tag '+(valid(x)?'confirmed':'neutral')+'">'+(valid(x)?'AI 분석':state==='rejected'?'반려':'보류')+'</span></div><p class="vision-surface-values">표면 설치율 '+(valid(x)?dailyPercent(x.effective):'—')+'</p><p class="detail-note"><span>측정 범위</span> · <span>'+esc(x.scope)+'</span></p></div>').join('')+'</div>':'';
      const targets=(d.target_results||[]).filter(x=>(d.targets||[]).some(t=>t.target_key===x.target_key));
      const metrics=targets.length?'<div class="metrics">'+targets.map(x=>'<div class="metric"><div class="metric-label">'+esc(x.target_key)+'</div><div class="metric-value numeric">'+(official&&x.quality_pass&&Number.isFinite(x.installed_percent)?Number(x.installed_percent).toFixed(2)+'%':'보류')+'</div></div>').join('')+'</div>':'';
      const context=dailyContextRows(d),observations=dailyObservationRows(d);
      const contextText=context.length?'<section class="vision-context"><strong>연결 작업 문맥</strong><p>'+context.map(x=>esc(dailyContextText(x))).join(' · ')+'</p><small>일정·현장 문맥이며 공식 작업 관측과 별도입니다.</small></section>':'';
      const observationText=observations.length?'<section class="vision-context vision-observations"><strong>활동 관측</strong><p>'+observations.map(x=>esc(dailyObservationText(x))).join(' · ')+'</p><small>작업별 관측의 유효성은 해당 작업 리뷰 상태를 따릅니다.</small></section>':'';
      const quality=d.quality_summary||{},qualityItems=[['관측',quality.minimum_observed_fraction],['최대 가림',quality.maximum_occlusion_fraction],['신뢰도',quality.minimum_mean_confidence],['선명도',quality.minimum_sharpness_score]].filter(([,value])=>Number.isFinite(value));
      const qualityText=qualityItems.length?'<p class="detail-note">사진 품질 · '+qualityItems.map(([label,value])=>label+' '+(label==='선명도'?Number(value).toFixed(0):Math.round(value*100)+'%')).join(' · ')+'</p>':'';
      const rejectButton=canReviewDaily()&&dailyId(d)&&dailyCandidateId(d)&&d.raw_result_sha256&&state!=='rejected'?'<button class="secondary daily-reject" data-daily-reject="'+esc(dailyId(d))+'">일일 분석 반려</button>':'';
      return '<article class="vision-day"><div class="vision-day-heading"><strong>'+esc(d.observation_date)+'</strong><span class="tag '+(state==='rejected'?'amber':official?'confirmed':phase==='recommendation'?'amber':'neutral')+'">'+label+'</span></div><p><span>촬영 시각</span> · '+esc(d.captured_at?stamp(d.captured_at):'확인 중')+'<br><span>분석 시각</span> · '+esc(d.analyzed_at?stamp(d.analyzed_at):'확인 중')+'</p><div class="photo-grid analysis">'+photos+'</div>'+surfaceMetrics+'<p class="detail-note">사진 표면 분석이며 작업 진척률과 별도입니다.</p>'+metrics+contextText+observationText+qualityText+(d.hold_reason?'<p class="detail-note">'+esc(d.hold_reason==='site_accuracy_not_approved'?'현장 정확도 승인 전 추천값입니다.':d.hold_reason==='quality_thresholds_not_met'?'품질 기준을 통과한 후보가 없습니다.':d.hold_reason==='no_successful_inference'?'성공한 추론 결과가 없습니다.':'분석 상태를 확인해 주세요.')+'</p>':'')+(rejectButton?'<div class="vision-daily-actions">'+rejectButton+'</div>':'')+'</article>';
    }).join('')+'</section>';
  }
  function photoFor(t){return t.latest_submission?.files?.[0]?.id||DailyPhoto?.forTask(t,dailyItems,{start:start(),end:finish()})||material?.tasks?.find(x=>x.task_id===t.id)?.analyses?.[0]?.observations?.at(-1)?.photo_file_id}
  function weekOptions(){return Array.from({length:weekCount()},(_,i)=>'<option value="'+(i+1)+'">제'+(i+1)+'주 · '+short(weekStart(i+1))+'</option>').join('')}
  function navigation(){
    queueMicrotask(()=>window.AlohaSiteLifecycle?.mount({api,session,sites,catalogue:catalogue(),link,refresh:async()=>{api.invalidate();sites=await api.sites();storeViews.clear();const active=catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed');if(page==='home'){if(active.length)await selectSite(active.some(s=>s.id===chosenSite)?chosenSite:active[0].id);else renderHome();}navigation();}}));
    $('.brand').href=link('index.html');
    if(session.role==='field')$('.brand').setAttribute('aria-label','담당 현장으로 이동');
    document.querySelectorAll('.tabs a').forEach(a=>{const file=a.getAttribute('href').split('?')[0];a.href=link(file);if(session.role==='field'&&file==='01-hq-review.html')a.textContent='현장 작업'});
    if($('.tabs'))$('.tabs').setAttribute('aria-label',siteTitle()+' 메뉴');
    document.querySelectorAll('a[data-live-file]').forEach(a=>a.href=link(a.dataset.liveFile));
    $('.site-list').innerHTML=catalogue().filter(s=>s.lifecycle_status!=='closed').map(s=>'<div class="site-entry"><a class="site '+(chosenSite===s.id?'active':'')+'" data-live-site="'+esc(s.id)+'" href="'+link('00-site-overview.html',null,s.id)+'"><span class="site-name">'+esc(s.name)+'<small>'+esc(s.connected?'':'자료 준비 중')+'</small></span>'+(s.actionsKnown?'<span class="badge" aria-label="대기 작업 '+s.count+'개">'+s.count+'</span>':'<span class="site-check" aria-label="대기 작업 확인 중">—</span>')+'</a></div>').join('');
    if($('#home-menu'))$('#home-menu').href=link('index.html');
    const review=$('.tabs a[href^="01-hq"] .badge');if(review){review.textContent=AlohaTaskSummary.summarize(all,requests).pending;review.classList.add('review-tab-count')}
    document.querySelectorAll('.footer,.home-footer,.demo').forEach(el=>{if(!el.closest('.demo-dialog'))el.innerHTML='<span>'+esc(site.timezone)+'</span><span>ALO YOGA / STORE PROJECTS</span>'});
  }
  async function load(){
    resetPhotos();
    storeViews.clear();const g=++generation;if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}detailGeneration++;storeGeneration++;material=null;storeScope={ready:false,connected:true,name:catalogue().find(s=>s.id===chosenSite)?.name};chatReady=false;chatChanged();preload.cancel();state('');
    const picker=$('#report-week')||$('#native-week');if(picker)picker.disabled=true;
    try{
      const dailyRequest=['home','gantt','review'].includes(page)?api.dailyRecords(site.code,{schedule_id:activeSchedule,date_from:start(),date_to:finish(),limit:31}).then(x=>({items:x.items||[]})).catch(e=>({items:[],error:e.message})):Promise.resolve({items:[]});
      const result=await Promise.all([api.tasks(site.code,activeSchedule,start()),api.tasks(site.code,activeSchedule),page==='report'?api.reportInput(site.code,activeSchedule,start(),'latest_approved'):Promise.resolve(null),site.role==='viewer'?Promise.resolve({items:[]}):api.changeRequests(site.code,activeSchedule),page==='report'?allReports(site.code,activeSchedule):Promise.resolve({items:[]}),dailyRequest,api.sites()]);
      if(g!==generation)return;
      loadedWeek=week;[tasks,all,material,requests,reports]=[result[0].items,result[1].items,result[2],result[3].items,result[4].items];sites=result[6];dailyItems=result[5].items;dailyError=result[5].error?'AI 일일 조회를 사용할 수 없습니다. 서버 배포 상태를 확인해 주세요.':'';
      const select=$('#report-week')||$('#native-week');if(select){select.innerHTML=weekOptions();select.value=week;}
      navigation();
      if(page==='home'){await refreshStore();if(g!==generation)return;renderHome()}else if(page==='gantt')renderGantt();else if(page==='review')renderReview();else renderReport();
      document.body.removeAttribute('data-loading');document.body.dataset.ready='true';chatReady=true;chatChanged();state('');
      if(page==='home')setTimeout(()=>{for(const id of ['costa-mesa','las-vegas'].filter(id=>id!==chosenSite&&sites.some(s=>s.code===id)))readStore(id,week).catch(()=>{})},500);
    }catch(e){document.body.removeAttribute('data-loading');error(e);document.body.setAttribute('data-load-error','true')}
    finally{if(g===generation&&picker)picker.disabled=creating}
  }
  function changeWeek(value){const completedMode=page==='review'&&scope==='completed';week=Number(value);selected=null;full=false;scope=completedMode?'completed':'week';filter='all';history.replaceState(null,'','?mode='+(page==='report'?'api':'aws')+'&week='+week+'&site='+encodeURIComponent(chosenSite)+(completedMode?'&scope=completed#completed-week-'+week:''));if(page==='home'&&chosenSite!=='brea')return selectSite(chosenSite);return load()}
  function addStore(e){e?.preventDefault();if(!api)return;if(page!=='home'){location.href=link('index.html')+'&add=1';return}AWSSiteCreate({api,onCreated:async created=>{sites=await api.sites();await selectSite(created.code);}})}
  function scheduleButton(){const record=AWSStoreChat.match(chosenSite,sites,session.site_code);$('.home-schedule-button')?.remove();if(record?.role!=='hq')return;const button=document.createElement('button');button.className='secondary home-schedule-button';button.textContent='공정표 등록·이력';button.onclick=()=>AWSScheduleIntake({api,site:record,onComplete:async()=>{api.invalidate();await selectSite(chosenSite)}});($('.home-site-info')||$('.brea-management')).append(button)}
  async function startPage(){
    try{({api,session}=await AWSConnection.open(null))}catch(e){error(e);return}
    if(session.role==='field'&&['home','review'].includes(page)){const requestedWeek=Number(params.get('week'));week=Number.isInteger(requestedWeek)&&requestedWeek>=1&&requestedWeek<=52?requestedWeek:6;location.replace('/fe/'+link('02-field-submission.html',null,session.site_code));return}
    // The final FE's SVG brand and sidebar are retained without substituting text.
    $('.powered').textContent='POWERED BY ALOHA';
    if(session.role!=='field'){const home=document.createElement('a');home.className='sidebar-home '+(page==='home'?'active':'');home.id='home-menu';home.href=link('index.html');home.innerHTML='<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M2 9.2 10 2l8 7.2M4.5 7.8V18h11V7.8M8 18v-6h4v6"/></svg><span>홈</span>';$('.site-group').prepend(home);}
    document.querySelectorAll('#report.modal,#reject-modal').forEach(e=>e.remove());
    document.querySelectorAll('.site-add,#add-site').forEach(e=>{if(session.role==='field'){e.remove();return}e.onclick=addStore;e.setAttribute('aria-disabled','true')});
    $('.side-footer strong').textContent=session.role==='field'?'현장관리자':'중앙관리자';
    $('.heading h1').textContent=titles[page];document.title='alo · '+titles[page];
    const status=document.createElement('p');status.id='live-state';status.className='live-state';status.setAttribute('role','status');$('.heading').after(status);
    if(page==='gantt')document.body.classList.add('gantt-screen');
    if(page==='review')document.body.classList.add('review-screen');
    if(page==='review'){
      $('.heading h1').textContent='브레아 매장';
      $('.head-actions').innerHTML='<label class="review-week-picker"><span>검토 주차</span><select id="native-week" aria-label="검토 주차">'+weekOptions()+'</select></label>';
      const routes=document.createElement('section');routes.className='review-routes';routes.setAttribute('aria-label','작업 처리 상태');$('.summary').replaceWith(routes);
    }else if(page==='gantt'){
      $('.head-actions').innerHTML='<button class="secondary" id="classify-tasks">작업 분류</button>';
    }else if(page==='home'){
      document.body.classList.add('home-screen');
      $('.head-actions').insertAdjacentHTML('afterbegin','<label class="home-week">조회 주차 <select id="native-week" aria-label="조회 주차">'+weekOptions()+'</select></label>');
    }
    if($('#native-week')){$('#native-week').value=week;$('#native-week').onchange=e=>changeWeek(e.target.value);}
    try{
      photos=ProjectPhotoLoader.create({api});photos.reset(photoScope);sites=await api.sites();site=sites.find(s=>s.code===session.site_code);if(!site)throw Error('접근 가능한 매장이 없습니다.');
      const canCreate=session.role==='hq'&&sites.some(s=>s.role==='hq');document.querySelectorAll('.site-add,#add-site').forEach(e=>{e.hidden=!canCreate;e.removeAttribute('aria-disabled')});
      $('.side-footer').insertAdjacentHTML('beforeend','<div class="account-links"><a href="/login">계정 · 로그아웃</a>'+(session.can_approve?'<a href="/account-requests">가입 승인 관리</a>':'')+'</div>');
      activeSchedule=session.schedule_id;
      if(page!=='home'&&chosenSite!=='brea'){
        const chosen=catalogue().find(s=>s.id===chosenSite);
        const connected=await AWSStoreChat.resolve({id:chosenSite,name:chosen?.name,sites,defaultCode:session.site_code,api,week});
        if(!connected.connected||!connected.schedule)throw Error(connected.reason||'이 매장의 공정표를 확인할 수 없습니다.');
        site=connected.site;activeSchedule=connected.schedule;activeOrigin=connected.origin;
      }
      actions=AWSActions({api,session:{...session,schedule_id:activeSchedule},site,refresh:load,onError:error,getTasks:()=>all,week:()=>week});
      if($('#classify-tasks')){if(site.role!=='hq')$('#classify-tasks').style.display='none';else $('#classify-tasks').onclick=()=>actions.classifyList();}
      if($('#native-requests')){if(site.role==='viewer')$('#native-requests').style.display='none';else $('#native-requests').onclick=actions.requestList;}
      if(page==='report')setupReport();
      if(page==='gantt'){$('#full-view').onclick=()=>{full=true;renderGantt()};$('#week-view').onclick=()=>{full=false;renderGantt()}}
      await load();
      if(page==='home'){
        let refreshing=false;
        const refreshHomeActions=async()=>{
          if(document.hidden||refreshing)return;refreshing=true;
          try{sites=await api.sites();navigation();renderMapSummary()}catch(e){if(e.status===401)location.href='/login'}finally{refreshing=false}
        };
        setInterval(refreshHomeActions,60000);
        document.addEventListener('visibilitychange',refreshHomeActions);window.addEventListener('focus',refreshHomeActions);
      }
      if(page==='home'&&params.has('add')&&canCreate)addStore();
    }catch(e){document.body.removeAttribute('data-loading');document.body.setAttribute('data-load-error','true');error(e)}
  }
  function pendingRows(counts){
    return '<span class="pending-breakdown">'+AlohaTaskSummary.rows(counts).map(r=>'<span class="pending-breakdown-row"><span>'+esc(r.label)+'</span><span>'+r.count+'건</span></span>').join('')+'</span>';
  }
  function selectedTaskCounts(rows,weekly,known=true){
    let total=$('#selected-task-total');
    if(!total){total=document.createElement('small');total.id='selected-task-total';$('#selected-name').after(total)}
    total.textContent=known?'총 '+rows.length+'개 작업':'';total.hidden=!known;
    const count=$('#selected-gantt');count.textContent=known?weekly.length+'개 작업':'—';
    const label=count.parentElement?.firstChild;if(label?.nodeType===3)label.nodeValue='선택 주차 작업';
  }
  function renderMapTotals(){
    if(page!=='home')return;
    const entries=catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed'),known=entries.filter(s=>s.actionsKnown);
    const cards=document.querySelectorAll('.home-stat');if(cards.length<3)return;
    cards.forEach(c=>c.querySelector('.home-stat-details')?.remove());
    const totals=[entries.length,known.length?known.reduce((n,s)=>n+s.count,0):'—',known.length?known.reduce((n,s)=>n+(s.pendingBreakdown?.change_request||0),0):'—'];
    const names=['지도에 표시한 매장','검토할 작업 · 전체 매장','그중 변경 요청 작업'];
    cards.forEach((c,i)=>{c.querySelector('strong').textContent=totals[i];c.querySelector('span').textContent=names[i]});
    for(const [index,items] of [[1,known.filter(s=>s.count).map(s=>[s.name,s.count])],[2,known.filter(s=>s.pendingBreakdown?.change_request).map(s=>[s.name,s.pendingBreakdown.change_request])]]){
      const detail=document.createElement('div');detail.className='home-stat-details pending-breakdown';
      detail.innerHTML=items.map(([name,count])=>'<span class="pending-breakdown-row"><span>'+esc(name)+'</span><span>'+count+'개 작업</span></span>').join('');
      cards[index].append(detail);
    }
  }
  function renderMapSummary(){
    const chosen=catalogue().find(s=>s.id===chosenSite),record=AWSStoreChat.match(chosenSite,sites,session?.site_code);
    if(!chosen)return;
    $('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone||'';
    $('#selected-status').textContent='';$('#selected-status').hidden=true;
    const counts=record?.pending_actions,hint=$('#selected-hint');
    const pendingTasks=counts?.task_count??counts?.total??0;
    hint.innerHTML=(pendingTasks?'<a href="'+link('01-hq-review.html')+'&scope=pending">확인 필요 '+pendingTasks+'개 작업 →</a>'+pendingRows(counts?.breakdown):'');
    renderMapTotals();
    if(!hint.innerHTML)hint.textContent=counts?'대기 중인 요청이 없습니다.':'';
    const button=hint.querySelector('[data-current-changes]');
    if(button)button.onclick=()=>{
      if(chosenSite==='brea')actions.requestList();
      else if(storeScope.schedule)AWSActions({api,session:{...session,schedule_id:storeScope.schedule},site:storeScope.site,refresh:async()=>{sites=await api.sites();renderMapSummary();navigation();AWSMap.draw(catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed'),chosenSite,selectSite)},onError:error,getTasks:()=>storeScope.all,week:()=>week}).requestList();
    };
  }
  function renderHome(){
    const entries=catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed');if(!entries.length){AWSMap.draw([],null,selectSite);document.querySelectorAll('.home-stat strong').forEach(e=>e.textContent='0');$('#selected-name').textContent='진행 중인 매장이 없습니다.';$('#selected-city').textContent='';$('#selected-hint').textContent='종료 매장 메뉴에서 자료를 조회하거나 복구를 신청하세요.';$('#selected-week').textContent='—';$('#selected-gantt').textContent='—';const photo=$('.selected-photo');photo.removeAttribute('src');photo.hidden=true;$('.selected-empty')?.remove();$('.selected-photo-label')?.remove();$('#open-site').removeAttribute('href');$('#open-site').setAttribute('aria-disabled','true');$('.brea-management').textContent='종료 매장 관리에서 복구 신청을 확인할 수 있습니다.';return;}if(!entries.some(s=>s.id===chosenSite))chosenSite=entries[0]?.id||'brea';
    const homePhoto=$('.selected-photo');if(!homePhoto.parentElement.classList.contains('home-photo-frame')){const frame=document.createElement('div');frame.className='home-photo-frame';homePhoto.before(frame);frame.append(homePhoto)}
    syncHomeWeek();
    if(chosenSite!=='brea'&&(!storeScope.ready||!storeScope.connected||storeScope.sourceOnly)){renderOtherStore(entries);scheduleButton();return}
    const c=storeScope,homeAll=chosenSite==='brea'?all:c.all,homeTasks=chosenSite==='brea'?tasks:c.tasks,homeRequests=chosenSite==='brea'?requests:c.requests,homeDaily=chosenSite==='brea'?dailyItems:c.dailyItems,homeStart=chosenSite==='brea'?start():c.start,homeEnd=chosenSite==='brea'?finish():c.end,homeSite=chosenSite==='brea'?site:c.site;
    const canReadRequests=chosenSite==='brea'||c.canReadRequests;
    const homeActions=chosenSite==='brea'?actions:AWSActions({api,session:{...session,schedule_id:c.schedule},site:c.site,refresh:()=>{storeViews.clear();return selectSite(chosenSite)},onError:error,getTasks:()=>c.all,week:()=>week});
    const chosen=entries.find(s=>s.id===chosenSite),connected=chosen.connected;
    const totals=document.querySelectorAll('.home-stat strong');[entries.length,homeAll.filter(t=>AlohaTaskSummary.pending(t,homeRequests)).length,(canReadRequests?homeRequests.filter(r=>r.status==='pending').length:'—')].forEach((n,i)=>totals[i].textContent=n);
    $('.home-stat span').textContent='지도에 표시한 매장';$('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone;
    $('#selected-status').textContent='';$('#selected-status').hidden=true;$('#selected-week').textContent=connected?'제'+week+'주':'미연결';$('#selected-gantt').textContent=connected?homeAll.length+'개 작업':'미연결';
    $('#selected-hint').innerHTML=connected?homeHint(homeAll,homeTasks,homeRequests):'현장 자료가 준비되지 않았습니다.';
    selectedTaskCounts(homeAll,homeTasks,connected);renderMapTotals();
    if(connected&&AWSStoreChat.match(chosenSite,sites,session?.site_code)?.pending_actions)renderMapSummary();
    const open=$('#open-site');open.onclick=null;open.textContent=connected?'매장 열기 →':'세부 자료 없음';open.setAttribute('aria-disabled',String(!connected));if(connected)open.href=link('00-site-overview.html');else open.removeAttribute('href');
    const latest=connected?DailyPhoto?.latest(homeDaily,{start:homeStart,end:homeEnd}):null;
    const photo=$('.selected-photo');photo.removeAttribute('src');photo.alt=latest?.provisional?'AI 추천 대표 사진 · 임시':'선택한 주차의 현장 사진';photo.hidden=true;
    $('.selected-empty')?.remove();$('.selected-photo-label')?.remove();if(latest){photo.insertAdjacentHTML('afterend','<div class="selected-photo-label">'+esc(DailyPhoto.homeLabel(latest))+'</div>');image(latest.photoId,photo,homeSite.code);}else photo.insertAdjacentHTML('afterend','<div class="selected-empty">'+(connected?'선택한 주차의 현장 사진이 없습니다.':'현장 자료 미연결')+'</div>');
    AWSMap.draw(entries,chosenSite,selectSite);$('.map-note').textContent='매장 위치 · Natural Earth';$('.map-legend span:last-child').textContent='매장을 선택하면 연결 상태와 현지 시간을 확인합니다.';
    const metrics=[['전체 간트 작업',homeAll.length],['진행 주차','제'+week+'주'],['완료 확인',homeAll.filter(t=>t.status==='confirmed').length],['이번 주 작업',homeTasks.length],['확인 필요',homeAll.filter(t=>AlohaTaskSummary.pending(t,homeRequests)).length],['추가 기간 요청',(canReadRequests?homeRequests.filter(r=>r.status==='pending').length:'—')]];
    const panel=$('.brea-management');panel.classList.add('store-summary');panel.innerHTML='<div class="summary-heading"><div><h2>'+esc(chosen.name)+' 전체 관리</h2><span>'+esc(connected?'제'+week+'주 · '+short(homeStart)+' – '+short(homeEnd):'자료 미연결')+'</span></div>'+(connected?'<a class="secondary" href="'+link('00-site-overview.html')+'">매장 관리 열기 →</a>':'')+'</div><div class="summary-metrics">'+metrics.map(([label,value])=>'<div class="summary-metric"><span>'+label+'</span><strong>'+esc(connected?value:'—')+'</strong></div>').join('')+'</div><div class="summary-detail-grid"><section><h3>본사 검토</h3>'+(connected?(homeAll.filter(t=>AlohaTaskSummary.pending(t,homeRequests)).map(t=>'<p><a href="'+link('01-hq-review.html',t.id)+'&scope=pending">'+esc(t.task_name)+' →</a></p>').join('')||'<p>대기 중인 검토가 없습니다.</p>'):'<p>매장 자료 연결 후 확인할 수 있습니다.</p>')+'</section><section><h3>추가 기간 요청</h3>'+(connected?(canReadRequests?homeRequests.filter(r=>r.status==='pending').map(r=>'<p><button class="secondary" data-home-request="'+r.id+'">'+esc(homeAll.find(t=>t.id===r.task_id)?.task_name||'변경 요청')+'</button></p>').join('')||'<p>대기 중인 요청이 없습니다.</p>':'<p>조회할 수 있는 요청이 없습니다.</p>'):'<p>매장 자료 연결 후 확인할 수 있습니다.</p>')+'</section></div>';
    panel.querySelectorAll('[data-home-request]').forEach(b=>b.onclick=()=>homeActions.thread(b.dataset.homeRequest));
    if(connected)warmHomePhotos();
    scheduleButton();
  }
  function syncHomeWeek(){
    const picker=$('#native-week');if(!picker)return;
    const c=storeScope,hasSchedule=chosenSite==='brea'||!!c.schedule;
    const group=picker.closest('.home-week');group.hidden=!hasSchedule;group.style.display=hasSchedule?'':'none';
    if(!hasSchedule)return;
    picker.innerHTML=chosenSite==='brea'?weekOptions():Array.from({length:c.weekCount},(_,i)=>'<option value="'+(i+1)+'">제'+(i+1)+'주 · '+short(iso(Date.parse(c.origin)+i*7*day))+'</option>').join('');
    picker.value=week;picker.disabled=chosenSite!=='brea'&&!c.ready;
  }
  function readStore(id,number){
    const key=id+':'+number,old=storeViews.get(key);
    if(old&&old.expires>Date.now())return old.promise;
    const chosen=catalogue().find(s=>s.id===id);
    const promise=AWSStoreChat.resolve({id,name:chosen?.name,sites,defaultCode:session.site_code,api,week:number}).catch(error=>{storeViews.delete(key);throw error});
    if(storeViews.size>=12)storeViews.delete(storeViews.keys().next().value);
    storeViews.set(key,{promise,expires:Date.now()+15000});return promise;
  }
  async function refreshStore(){
    const token=++storeGeneration,id=chosenSite,number=week;
    if(id==='brea')return;
    try{const value=await readStore(id,number);if(token===storeGeneration&&id===chosenSite&&number===week)storeScope=value}
    catch(e){if(token===storeGeneration)storeScope={ready:true,connected:false,name:catalogue().find(s=>s.id===id)?.name,reason:'매장 자료 조회에 실패했습니다. '+e.message}}
    chatChanged();
  }
  async function selectSite(id){
    const token=++storeGeneration,number=week,panel=$('.brea-management');panel.setAttribute('aria-busy','true');
    document.querySelectorAll('[data-live-site]').forEach(el=>el.dataset.pending=String(el.dataset.liveSite===id));
    try{
      let next;
      if(id==='brea'&&['brea','brea-weekly-test-20261109'].includes(site.code)&&loadedWeek===number)next={ready:true,connected:true};
      else next=await readStore(id,number);
      if(token!==storeGeneration||number!==week)return;
      resetPhotos();
      if(id==='brea'&&next.all){all=next.all;tasks=next.tasks;requests=next.requests;dailyItems=next.dailyItems;dailyError=next.dailyError||'';activeOrigin=next.origin;activeSchedule=next.schedule;loadedWeek=number}
      chosenSite=id;storeScope=next;history.replaceState(null,'',link('index.html'));navigation();renderHome();chatChanged();
    }catch(e){if(token===storeGeneration)error(e)}
    finally{if(token===storeGeneration){panel.setAttribute('aria-busy','false');document.querySelectorAll('[data-live-site]').forEach(el=>delete el.dataset.pending)}}
  }
  function renderOtherStore(entries){
    const chosen=entries.find(s=>s.id===chosenSite),c=storeScope,connected=c.ready&&c.connected;
    if(c.sourceOnly){renderArchiveStore(entries,chosen,c);return}
    const label=!c.ready?'':connected?'':c.registered?'공정표 자료 필요':'자료 준비 중';
    const displayed=entries.map(s=>s.id===chosenSite?{...s,connected,count:c.all?.filter(t=>AlohaTaskSummary.pending(t,c.requests)).length||0}:s);
    AWSMap.draw(displayed,chosenSite,selectSite);
    const totals=document.querySelectorAll('.home-stat strong');[entries.length,connected?c.all.filter(t=>AlohaTaskSummary.pending(t,c.requests)).length:'—',connected&&c.canReadRequests?c.requests.filter(r=>r.status==='pending').length:'—'].forEach((n,i)=>totals[i].textContent=n);
    $('.home-stat span').textContent='매장 목록';$('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone;
    $('#selected-status').textContent=label;$('#selected-status').hidden=!label;$('#selected-week').textContent=connected?'제'+week+'주':'—';$('#selected-gantt').textContent=connected?c.all.length+'개 작업':'—';
    $('#selected-hint').innerHTML=connected?homeHint(c.all,c.tasks,c.requests):esc(c.reason||'');
    selectedTaskCounts(c.all||[],c.tasks||[],connected);renderMapTotals();
    if(connected&&AWSStoreChat.match(chosenSite,sites,session?.site_code)?.pending_actions)renderMapSummary();
    const photo=$('.selected-photo');photo.removeAttribute('src');photo.hidden=true;$('.selected-empty')?.remove();$('.selected-photo-label')?.remove();
    const latest=connected?DailyPhoto?.latest(c.dailyItems,{start:c.start,end:c.end}):null;
    if(latest){photo.insertAdjacentHTML('afterend','<div class="selected-photo-label">'+esc(DailyPhoto.homeLabel(latest))+'</div>');image(latest.photoId,photo,c.site.code);}
    else photo.insertAdjacentHTML('afterend','<div class="selected-empty">'+(connected?(c.dailyError?'현장 사진을 불러오지 못했습니다.':'선택한 주차의 현장 사진이 없습니다.'):esc(label))+'</div>');
    const open=$('#open-site');open.onclick=null;open.textContent=connected?'매장 열기 →':'세부 자료 없음';open.setAttribute('aria-disabled',String(!connected));if(connected)open.href=link('00-site-overview.html');else open.removeAttribute('href');
    $('.map-note').textContent='매장 위치 · Natural Earth'+(AWSStoreChat.mappable(chosen)?'':' 선택 매장의 위치가 미등록되어 지도 핀은 표시하지 않습니다.');
    $('.brea-management').innerHTML='<div class="summary-heading"><h2>'+esc(chosen.name)+' 현황</h2><span>'+esc(label)+'</span></div>'+(connected?'<p>보고 주차: '+esc(c.start)+' / 이번 주 작업 '+c.tasks.length+'개</p><div class="summary-detail-grid">'+c.tasks.map(t=>'<section><h3>'+esc(t.task_name)+'</h3><p>'+esc(t.planned_start)+' – '+esc(t.planned_finish)+'</p><p>'+esc(labels[t.status]||t.status)+'</p></section>').join('')+'</div>':'<p>'+esc(c.reason||'자료 확인 중…')+'</p>');
    document.querySelectorAll('.footer,.home-footer,.demo').forEach(el=>{if(!el.closest('.demo-dialog'))el.innerHTML='<span>'+esc(chosen.name)+' · '+esc(label)+'</span><span>ALO YOGA / STORE PROJECTS</span>'});
  }
  function renderArchiveStore(entries,chosen,c){
    const v=c.source;selectedTaskCounts([],[],false);
    AWSMap.draw(entries,chosenSite,selectSite);
    const totals=document.querySelectorAll('.home-stat strong');[entries.length,'—','—'].forEach((n,i)=>totals[i].textContent=n);
    $('.home-stat span').textContent='매장 목록';$('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone;
    $('#selected-status').textContent='';$('#selected-status').hidden=true;$('#selected-week').textContent='공정표 미등록';$('#selected-gantt').textContent='공정표 미등록';
    $('#selected-hint').textContent='원본 사진 '+v.photo_count.toLocaleString()+'장과 영역 분석 JSON '+v.json_count.toLocaleString()+'개를 확인했습니다. 사진 날짜·자료 종류를 AI에게 질문할 수 있습니다.';
    const photo=$('.selected-photo');photo.removeAttribute('src');photo.hidden=true;$('.selected-empty')?.remove();photo.insertAdjacentHTML('afterend','<div class="selected-empty">AWS 원본 사진 '+v.photo_count.toLocaleString()+'장 보관</div>');
    const open=$('#open-site');open.onclick=null;open.textContent='세부 자료 없음';open.setAttribute('aria-disabled','true');open.removeAttribute('href');
    renderMapTotals();
    $('.map-note').textContent='AWS 원본 자료 연결 · 작업별 일정·진행률은 해당 공정표와 작업별 결과 등록이 필요합니다.'+(AWSStoreChat.mappable(chosen)?'':' 선택 매장의 위치가 미등록되어 지도 핀은 표시하지 않습니다.');
    $('.brea-management').innerHTML='<div class="summary-heading"><h2>'+esc(chosen.name)+' AWS 보관 자료</h2><span>원본 자료 연결</span></div><div class="summary-metrics"><div class="summary-metric"><span>원본 사진</span><strong>'+v.photo_count.toLocaleString()+'장</strong></div><div class="summary-metric"><span>영역 분석 JSON</span><strong>'+v.json_count.toLocaleString()+'개</strong></div><div class="summary-metric"><span>파일명 기준 사진 기간</span><strong>'+esc(v.first_date)+' – '+esc(v.last_date)+'</strong></div></div><p>샘플 JSON에서 확인한 항목: '+esc(v.sample_labels.join(', '))+'</p><p>공정표와 작업별 진행률은 아직 등록되지 않았습니다. 영역 이름을 설치율이나 완료 여부로 환산하지 않습니다.</p>';
    document.querySelectorAll('.footer,.home-footer,.demo').forEach(el=>{if(!el.closest('.demo-dialog'))el.innerHTML='<span>'+esc(chosen.name)+' · AWS 원본 자료 목록 기준</span><span>ALO YOGA / STORE PROJECTS</span>'});
  }
  function ganttRange(from,to,start,finish){
    if(![from,to,start,finish].every(Number.isFinite)||to<from)return{left:0,width:0};
    const a=Math.max(from,start),b=Math.min(to,finish),span=to-from+day;
    if(b<a)return{left:0,width:0};
    const left=(a-from)/span*100,width=Math.min(100-left,(b-a+day)/span*100);
    return{left,width};
  }
  function renderGantt(){
    $('.heading h1').textContent=siteTitle();$('.heading p').textContent='';
    $('.timeline-title .muted').textContent=(all.length?all.map(t=>t.planned_start).sort()[0]+' – '+all.map(t=>t.planned_finish).sort().at(-1):'일정 없음')+' · 주차를 선택하면 확대됩니다.';
    $('.demo-today')?.remove();
    const today=new Intl.DateTimeFormat('en-CA',{timeZone:site.timezone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
    const progress=AlohaTaskSummary.currentProgress(all,activeOrigin,site.timezone,today),progressLabel=progress.basis==='demo'?reportText('진행 기준','Progress as of'):reportText('현장 오늘','Today at site');if(site.lifecycle_status==='closed')progress.week=null;
    const badge=document.createElement('span');badge.className='demo-today';badge.textContent=progressLabel+' '+(progress.date?progress.date.replaceAll('-','.'):reportText('미확인','unavailable'));$('.timeline-title').append(badge);
    $('#weeks').style.gridTemplateColumns='repeat('+weekCount()+',minmax(45px,1fr))';
    $('#weeks').innerHTML=Array.from({length:weekCount()},(_,i)=>'<button class="week '+(i+1===week&&!full?'active':'')+'" data-week="'+(i+1)+'" aria-pressed="'+(i+1===week)+'" data-current="'+(i+1===progress.week)+'"'+(i+1===progress.week?' aria-current="date" title="'+esc(reportText('현재 진행 주차','Current progress week')+' · '+progressLabel+' '+progress.date.replaceAll('-','.'))+'"':'')+'>W'+(i+1)+'<small>'+short(weekStart(i+1))+'</small></button>').join('');
    $('#weeks').querySelectorAll('[data-week]').forEach(b=>b.onclick=()=>changeWeek(b.dataset.week));
    const rows=full?all:tasks,from=Date.parse(full?weekStart(1):start())-(full?0:day),to=full?Date.parse(weekStart(weekCount()))+6*day:Date.parse(finish())+day,cols=full?weekCount():9,span=(to-from)/day+1;
    selected=rows.some(t=>t.id===selected)?selected:rows.find(pending)?.id||rows[0]?.id;
    $('#gantt-title').textContent=(full?'전체 간트':'제'+week+'주 작업')+' · '+rows.length+'건';$('#gantt-period').textContent=short(iso(from))+' – '+short(iso(to));
    $('#full-view').classList.toggle('active',full);$('#week-view').classList.toggle('active',!full);
    const cells=show=>Array.from({length:cols},(_,i)=>{const d=iso(from+i*day);return '<div class="day '+(!full&&i===0?'lead':!full&&i===8?'trail':'')+(!full&&d===today?' day-today':'')+'">'+(show?(full?'W'+(i+1):short(d)+' <small>('+['일','월','화','수','목','금','토'][new Date(d).getUTCDay()]+')</small>'):'')+'</div>'}).join('');
    const todayOffset=(Date.parse(today)-from)/day;
    const marker=!full&&todayOffset>=0&&todayOffset<span?'<span class="today-marker" style="left:'+((todayOffset+.5)/span*100)+'%" aria-hidden="true"></span>':'';
    $('#chart').innerHTML=(full?'':'<div class="week-band"><div class="band-label">시작 주차 구분</div><div class="band-track"><span class="previous-band">지난주</span><span class="current-band">제'+week+'주 · '+short(start())+' – '+short(finish())+'</span><span class="next-band">다음주</span></div></div>')+'<div class="chart-row chart-header"><div class="task-label">간트 작업 / 원본 ID</div><div class="track" style="--cols:'+cols+'">'+cells(true)+marker+'</div></div>'+rows.map(t=>{
      const {left,width}=ganttRange(from,to,Date.parse(t.planned_start),Date.parse(t.planned_finish));
      const request=requests.find(r=>r.task_id===t.id&&r.status==='pending'),extension=ganttRange(from,to,Date.parse(t.planned_finish)+day,Date.parse(request?.proposed_finish));
      const origin=t.planned_start<start()?'지난주부터':'이번 주 시작';
      return '<div class="chart-row '+(t.id===selected?'is-selected ':'')+(t.status==='confirmed'?'state-confirmed':t.status==='completion_requested'?'state-request':'state-planned')+'" data-id="'+esc(t.id)+'" role="button" tabindex="0" aria-label="'+esc(t.task_name)+' 일정과 이력 보기"><div class="task-label" title="'+esc(t.task_name)+'"><span>'+esc(t.source_task_id)+'</span>'+esc(t.task_name)+'<small class="row-meta">'+esc((full?short(t.planned_start)+' – '+short(t.planned_finish):origin)+' · '+AWSView.status(t,requests))+'</small></div><div class="track" style="--cols:'+cols+'">'+cells(false)+(width?'<span class="bar" style="left:'+left+'%;width:'+width+'%"></span>':'')+(extension.width?'<span class="bar requested" style="left:'+extension.left+'%;width:'+extension.width+'%"></span>':'')+marker+'</div></div>';
    }).join('');
    $('#chart').querySelectorAll('[data-id]').forEach(b=>{b.onpointerenter=b.onfocus=()=>preloadTask(rows.find(t=>t.id===b.dataset.id)).catch(()=>{});b.onclick=()=>{selected=b.dataset.id;$('#chart').querySelectorAll('[data-id]').forEach(row=>row.classList.toggle('is-selected',row.dataset.id===selected));detail(selected,$('.main > .panel'),true)};b.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();b.click()}}});
    $('.legend').innerHTML='<span><i class="swatch-planned"></i>계획 작업</span><span><i class="swatch-selected"></i>선택 작업</span><span><i class="swatch-extension"></i>추가 기간 요청</span><span><i class="swatch-request"></i>완료 확인 요청</span><span><i class="swatch-confirmed"></i>완료 확인</span>';
    warmTasks(rows);if(selected)detail(selected,$('.main > .panel'),true);else $('.main > .panel').innerHTML='<p>해당 주차의 작업이 없습니다.</p>';
  }
  function bindReviewQueueToggle(){
    const panel=$('.review'),queue=$('.queue'),heading=$('.review-heading-line');
    if(!panel||!queue||!heading)return;
    queue.id='review-task-queue';
    if(!$('#review-queue-toggle'))heading.insertAdjacentHTML('afterbegin','<button type="button" id="review-queue-toggle" class="review-queue-toggle" aria-controls="review-task-queue"><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="3" y="3.5" width="14" height="13" rx="2.2"/><path d="M7.5 3.5v13"/><path d="M4.5 5h1.5v10H4.5z" fill="currentColor" fill-opacity=".12" stroke="none"/></svg></button>');
    const button=$('#review-queue-toggle');
    const apply=()=>{
      const collapsed=panel.classList.contains('review-queue-collapsed'),label=collapsed?'작업 목록 펼치기':'작업 목록 접기';
      queue.hidden=collapsed;button.setAttribute('aria-expanded',String(!collapsed));button.setAttribute('aria-controls',queue.id);button.setAttribute('aria-label',label);button.title=label;
    };
    button.onclick=()=>{panel.classList.toggle('review-queue-collapsed');apply()};apply();
  }
  function renderReview(){
    $('.heading h1').textContent=siteTitle();$('.heading p').textContent='';
    const completed=all.filter(t=>AWSView.group(t,requests)==='done'),base=scope==='completed'?completed:scope==='pending'?all.filter(pending):scope==='all'?all:tasks;
    const counts=Object.fromEntries(AWSView.groups.map(g=>[g.key,all.filter(t=>AWSView.group(t,requests)===g.key).length]));
    if(filter!=='all'&&!counts[filter])filter='all';
    $('.review-routes').innerHTML='<div class="review-route-heading"><div><div class="review-heading-line"><h2>작업 처리 상태</h2><button type="button" class="review-all-filter" data-filter="all" aria-pressed="'+(scope==='all'&&filter==='all')+'">전체 작업 '+all.length+'건</button></div><p>확인할 상태를 선택하세요. 자료 출처는 ID 옆에 표시됩니다.</p></div><button type="button" class="secondary" data-request-history aria-haspopup="dialog">일정·작업 변경 요청</button></div><div class="review-route-options" role="group" aria-label="작업 상태별 필터">'+AWSView.groups.map(g=>'<button type="button" class="review-route-card group-'+g.key+'" data-filter="'+g.key+'" aria-pressed="'+(filter===g.key)+'" '+(!counts[g.key]?'disabled':'')+'><span><strong>'+g.label+'</strong><small>'+g.hint+'</small></span><b>'+counts[g.key]+'건</b></button>').join('')+'</div>';
    $('#daily-surface-review')?.remove();
    bindReviewQueueToggle();
    $('.review-routes').querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{scope='all';filter=b.dataset.filter;selected=null;renderReview()});
    if(site.role==='viewer')$('[data-request-history]').style.display='none';else $('[data-request-history]').onclick=actions.requestList;
    const rows=base.filter(t=>filter==='all'||AWSView.group(t,requests)===filter);
    selected=rows.some(t=>t.id===selected)?selected:scope==='completed'?rows.find(t=>completedWeek(t)===week)?.id:rows.find(pending)?.id||rows[0]?.id;
    const card=t=>'<button class="task '+(selected===t.id?'selected':'')+'" data-task="'+esc(t.id)+'" aria-current="'+(selected===t.id)+'"><div class="task-body">'+(photoFor(t)?'<img data-file="'+esc(photoFor(t))+'" alt="">':'<span class="task-no-thumb" aria-hidden="true">'+(t.status==='confirmed'?'✓':'—')+'</span>')+'<div class="task-copy"><div class="task-meta"><span class="task-id">ID '+esc(t.source_task_id)+'</span>'+sourceChip(t)+'</div><div class="task-name">'+esc(t.task_name)+'</div><div class="task-date">'+short(t.planned_start)+' – '+short(t.planned_finish)+'</div></div><div class="task-bottom">'+tag(t)+'</div></div></button>';
    $('.queue').innerHTML='<div class="queue-title">'+(scope==='week'?'제'+week+'주 작업':scope==='pending'?'전체 확인 필요':scope==='completed'?'전체 완료 이력':filter==='all'?'전체 작업':AWSView.groups.find(g=>g.key===filter).label+' · 전체')+'<span class="badge">'+rows.length+'</span></div><div class="review-scope" role="group" aria-label="조회 범위"><button data-scope="week" class="'+(scope==='week'?'active':'')+'" aria-pressed="'+(scope==='week')+'">이번 주 '+tasks.length+'</button><button data-scope="pending" class="'+(scope==='pending'?'active':'')+'" aria-pressed="'+(scope==='pending')+'">확인 필요 '+all.filter(pending).length+'</button><button data-scope="completed" class="'+(scope==='completed'?'active':'')+'" aria-pressed="'+(scope==='completed')+'">완료 이력 '+completed.length+'</button></div><div id="task-list">'+(scope==='completed'?completedGroups(rows,card):(rows.map(card).join('')||'<p class="review-empty">이 조건에 해당하는 작업이 없습니다.</p>'))+'</div>';
    $('.queue').querySelectorAll('[data-scope]').forEach(b=>b.onclick=()=>{scope=b.dataset.scope;filter='all';selected=null;history.replaceState(null,'',link('01-hq-review.html')+'&scope='+scope+(scope==='completed'?'#completed-week-'+week:''));renderReview()});
    $('#task-list').querySelectorAll('[data-task]').forEach(b=>b.onclick=()=>{selected=b.dataset.task;analysisView='analysis';$('#task-list').querySelectorAll('[data-task]').forEach(row=>{row.classList.toggle('selected',row.dataset.task===selected);row.setAttribute('aria-current',String(row.dataset.task===selected))});detail(selected,$('#detail'))});images($('#task-list'));if(scope==='completed')focusCompletedWeek();
    warmTasks(rows);$('#task-list').querySelectorAll('[data-task]').forEach(b=>b.onpointerenter=b.onfocus=()=>preloadTask(rows.find(t=>t.id===b.dataset.task)).catch(()=>{}));if(selected)detail(selected,$('#detail'));else $('#detail').innerHTML='<p class="review-empty">'+(scope==='completed'?reportText('이 주차에 해당하는 처리 이력이 없습니다.','No processed task history for this week.'):'다른 상태를 선택해 주세요.')+'</p>';
  }
  function timeline(items,limit=5){return '<ol class="task-timeline">'+items.slice(-limit).reverse().map(e=>'<li><i></i><div><time>'+esc(stamp(e.occurred_at))+'</time><b>'+esc(eventLabels[e.event_type]||e.event_type)+'</b>'+(e.body?'<p>'+esc(e.body)+'</p>':'')+'</div></li>').join('')+'</ol>'}
  async function detail(id,container,compact=false){
    if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}const dg=++detailGeneration,g=generation;const snapshot=all.find(t=>t.id===id);if(container.dataset.task!==id){container.dataset.task=id;container.innerHTML=snapshot?'<div class="detail-head"><h2>'+esc(snapshot.task_name)+'</h2>'+tag(snapshot)+'</div><p>'+short(snapshot.planned_start)+' – '+short(snapshot.planned_finish)+'</p><div class="detail-skeleton" aria-hidden="true"></div>':''}container.dataset.loaded='false';container.setAttribute('aria-busy','true');
    try{
      const range=t=>({date_from:scope!=='week'?(t.planned_start||start()):start(),date_to:scope!=='week'?(t.planned_finish||finish()):finish()});
      const speculativeRange=!compact&&snapshot?.processing_route==='ai'?range(snapshot):null;
      const reportRequest=speculativeRange?(material?Promise.resolve(material):api.reportInput(site.code,activeSchedule,start())):null;
      const visionRequest=speculativeRange?Promise.allSettled([reportRequest,api.dailyRecords(site.code,{schedule_id:activeSchedule,...speculativeRange,task_id:id,limit:31})]):null;
      const [t,h]=await Promise.all([api.taskDetail(site.code,activeSchedule,id,detailWeek()),api.history(site.code,activeSchedule,id)]);
      if(dg!==detailGeneration||g!==generation||id!==selected)return;
      let visionItems=[],visionError='',detailMaterial=material;
      if(!compact&&t.processing_route==='ai'){
        const actualRange=range(t),sameRange=speculativeRange&&speculativeRange.date_from===actualRange.date_from&&speculativeRange.date_to===actualRange.date_to;
        const results=await (sameRange?visionRequest:Promise.allSettled([reportRequest||(!detailMaterial?api.reportInput(site.code,activeSchedule,start()):Promise.resolve(detailMaterial)),api.dailyRecords(site.code,{schedule_id:activeSchedule,...actualRange,task_id:id,limit:31})]));
        if(results[0].status==='fulfilled'){detailMaterial=results[0].value;if(dg===detailGeneration&&g===generation&&id===selected)material=detailMaterial}else visionError='AI 작업 자료를 불러올 수 없습니다.';
        if(results[1].status==='fulfilled')visionItems=results[1].value.items||[];else visionError='AI 일일 조회를 사용할 수 없습니다.';
      }
      if(dg!==detailGeneration||g!==generation||id!==selected)return;
      const sub=t.latest_submission,m=detailMaterial?.tasks?.find(x=>x.task_id===id),series=m?.analyses||[],photos=sub?.files||[],request=requests.filter(r=>r.task_id===id);
      const reviewed=h.items.filter(e=>['review_accept','review_reject','completion_confirm'].includes(e.event_type)).at(-1),completed=h.items.filter(e=>e.event_type==='completion_confirm').at(-1);
      const facts='<dl class="task-facts"><div><dt>계획 시작</dt><dd>'+short(t.planned_start)+'</dd></div><div><dt>계획 종료</dt><dd>'+short(t.planned_finish)+'</dd></div>'+(t.status==='confirmed'&&completed?'<div><dt>완료 확인일</dt><dd>'+esc(stamp(completed.occurred_at))+'</dd></div>':'')+'<div><dt>최근 본사 검토</dt><dd>'+esc(reviewed?stamp(reviewed.occurred_at):'아직 없음')+'</dd></div></dl>';
      const extensions=request.map(r=>'<section class="panel-extension"><h3>일정·작업 변경 요청 <span class="pill amber">'+esc(actions.statusLabel(r.status))+'</span></h3><h4>'+esc(r.task_name)+'</h4><p>'+esc(r.reason)+'</p><button class="secondary" data-request="'+esc(r.id)+'">변경 내용·대화 보기 →</button></section>').join('');
      if(compact){
        container.innerHTML='<div class="task-panel-kicker">선택한 작업 · ID '+esc(t.source_task_id)+'</div><div class="task-panel-heading"><h3>'+esc(t.task_name)+'</h3>'+tag(t).replace('group-'+AWSView.group(t,requests),tone(t))+'</div>'+facts+(photoFor(t)?'<figure class="photo panel-photo"><img data-file="'+esc(photoFor(t))+'" alt="'+esc(t.task_name)+' 증빙 사진"><figcaption>'+(sub?'촬영 · '+esc(stamp(sub.details.captured_at)):'AI 관측 사진')+'</figcaption></figure>':'<p class="no-photo">아직 연결된 증빙 사진이 없습니다.</p>')+'<section class="task-panel-history"><h4>작업·검토 이력</h4>'+timeline(h.items)+'</section>'+extensions+'<div class="buttons"><a class="secondary" href="'+link('01-hq-review.html',id)+'">사진·검토 상세 →</a></div>';
      }else{
        const evidence=sub?'현장 담당자 제출 · '+sub.details.attempt+'차':series.length?'고정 카메라 · AI 분석 결과':t.processing_route==='ai'?'AI 관측 대상 · 분석 자료 미연결':'현장 제출 대상 · 증빙 미제출';
        let body='<div class="detail-head"><h2>'+esc(t.task_name)+'</h2>'+tag(t)+'</div><div class="detail-sub">ID '+esc(t.source_task_id)+' · 계획 '+short(t.planned_start)+' – '+short(t.planned_finish)+'</div><div class="review-evidence-source">'+sourceChip(t)+'<span>'+evidence+'</span></div>';
        if(t.latest_review?.event_type==='review_reject')body+='<section class="review-return" id="rejection-reason"><div class="review-return-head"><strong>반려 사유</strong><span>본사 · '+esc(stamp(t.latest_review.occurred_at))+'</span></div><p data-no-translate>'+esc(t.latest_review.body)+'</p></section>';
        body+=(t.handoffs||[]).map(x=>'<section class="review-return"><strong>현장 확인 요청</strong><p>'+esc(x.body)+'</p></section>').join('');

        if(series.length){
          body+='<div class="photo-tabs"><button id="analysis-view-tab" class="'+(analysisView==='analysis'?'active':'')+'">원본·분석 결과</button><button id="timeline-view-tab" class="'+(analysisView==='timeline'?'active':'')+'">사진 비교</button></div>';
          body+=series.map(s=>{const latest=s.observations.at(-1),first=s.observations[0];return '<section><p class="detail-note">'+esc(s.region+' / '+s.view_key)+'</p><div class="photo-grid analysis">'+(analysisView==='timeline'?figure(first.photo_file_id,'기준 사진',first.date)+figure(latest.photo_file_id,'최근 사진',latest.date):figure(latest.photo_file_id,'원본 · 분석 적용 전',latest.date)+(latest.overlay_file_id?figure(latest.overlay_file_id,'AI 분석 표시 · 같은 사진',latest.date):'<p class="review-no-photo">연결된 오버레이가 없습니다.</p>'))+'</div><div class="metrics">'+Object.entries(latest.values).map(([key,n])=>'<div class="metric"><div class="metric-label">'+esc(latest.labels?.[key]||key)+'</div><div class="metric-value numeric">'+Number(n).toFixed(2)+'%</div></div>').join('')+'</div></section>'}).join('');
          body+='<p class="detail-note">설치 ÷ (설치 + 미설치), 인식 불가 제외 · 관측 결과 수락과 완료 확인은 구분합니다.</p>';
        }
        if(sub)body+='<div class="photo-grid '+(photos.length===1?'single':'')+'">'+photos.map(f=>figure(f.id,'최근 제출 사진 · '+sub.details.attempt+'차',stamp(sub.details.captured_at))).join('')+'</div><div class="report-text"><span>현장 담당자 보고 · 진행률 '+esc(sub.details.progress_percent)+'%</span><p>'+esc(sub.body||'')+'</p></div>';
        if(t.processing_route==='ai')body+=visionDailyPanel(visionItems,visionError,t.surface_type);
        if(!series.length&&!sub)body+='<div class="review-no-photo">이 작업에 등록된 사진·분석 자료가 없습니다. 일정과 현재 이력부터 확인할 수 있습니다.</div>';
        body+=facts+extensions;
        const obs=(t.observations||[]).filter(o=>o.status==='observed'&&(scope!=='week'||o.observation_date>=start()&&o.observation_date<=finish()));
        const targets=[...(sub?[{id:sub.id,kind:'target_event_id',label:'현장 제출 '+sub.details.attempt+'차 · '+sub.details.progress_percent+'%'}]:[]),...obs.map(o=>({id:o.id,kind:'observation_id',label:'AI '+o.target_key+' / '+o.view_key+' · '+o.observation_date}))];
        if(site.role==='hq'&&targets.length&&t.status!=='confirmed')body+='<div class="actions"><span class="action-note">관측·증빙 수락과 작업 완료 확인은 별도로 기록합니다.</span><div class="buttons"><button class="secondary" id="reject">반려</button><button class="primary" id="accept">'+(sub?'제출 내용 수락':'관측 결과 수락')+'</button>'+(sub?.details.progress_percent===100?'<button class="confirm-button" id="complete">완료 확인</button>':'')+'</div></div>';
        body+='<section class="review-history"><div class="review-history-head"><h3>최근 작업·검토 이력</h3><button class="secondary" id="all-history">전체 이력 보기 →</button></div>'+timeline(h.items,3)+'</section>';
        container.innerHTML=body;
        for(const [selector,outcome] of [['#reject','reject'],['#accept','accept'],['#complete','complete']])container.querySelector(selector)?.addEventListener('click',()=>review(t,targets,outcome));
        container.querySelector('#all-history').onclick=()=>U.dialog('작업·검토 이력 · '+t.task_name,timeline(h.items,h.items.length),{wide:true});
        container.querySelector('#analysis-view-tab')?.addEventListener('click',()=>{analysisView='analysis';detail(id,container)});
        container.querySelector('#timeline-view-tab')?.addEventListener('click',()=>{analysisView='timeline';detail(id,container)});
      }
      container.querySelectorAll('[data-request]').forEach(b=>b.onclick=()=>actions.thread(b.dataset.request));container.querySelectorAll('[data-daily-reject]').forEach(b=>b.onclick=()=>dailyReview(visionItems.find(x=>String(dailyId(x))===b.dataset.dailyReject)));images(container);container.dataset.loaded='true';container.setAttribute('aria-busy','false');if(!compact&&t.processing_route==='ai')detailPollTimer=setTimeout(()=>{detailPollTimer=null;if(document.visibilityState==='visible'&&g===generation&&dg===detailGeneration&&id===selected)detail(id,container,false)},30000);
    }catch(e){if(dg===detailGeneration){container.innerHTML='<p role="alert">'+esc(e.message)+'</p>';container.dataset.loaded='error';container.setAttribute('aria-busy','false');error(e)}}
  }
  function review(task,targets,outcome="accept"){
    const d=U.dialog('본사 검토 · '+task.task_name,'<form class="live-form" id="aws-review"><label>검토 대상<select name="target">'+targets.map((x,i)=>'<option value="'+i+'">'+esc(x.label)+'</option>').join('')+'</select></label><label>결정<select name="outcome"><option value="accept">관측·증빙 수락</option><option value="reject">반려 · 재제출 요청</option><option value="complete">작업 완료 확인</option></select></label><label>사유<textarea name="body" maxlength="4000"></textarea></label><p>100% 증빙을 수락한 뒤에도 완료 확인을 별도로 남길 수 있습니다.</p><p role="alert"></p><button class="primary">검토 기록 저장</button></form>');
    const f=d.el.querySelector('form'),id=crypto.randomUUID();f.elements.outcome.value=outcome;f.elements.body.required=outcome==='reject';f.elements.outcome.onchange=()=>f.elements.body.required=f.elements.outcome.value==='reject';
    f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{const target=targets[Number(f.elements.target.value)];await api.review(site.code,activeSchedule,task.id,{id,outcome:f.elements.outcome.value,[target.kind]:target.id,body:f.elements.body.value});d.close();await load()}catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
  }
  function dailyReview(item){
    if(!item||!canReviewDaily())return;
    const dailyRecordId=dailyId(item),candidateId=dailyCandidateId(item),d=U.dialog('일일 분석 반려','<form class="live-form" id="aws-daily-review"><p>선택한 날짜의 전체 표면 분석과 연결된 자동 관측 효력을 제외합니다. 원본 사진과 JSON은 보존됩니다.</p><label>반려 사유<textarea name="body" maxlength="4000" required></textarea></label><p role="alert"></p><button class="primary">반려 기록 저장</button></form>');
    const f=d.el.querySelector('form');f.onsubmit=async e=>{e.preventDefault();const body=f.elements.body.value.trim();if(!body){f.querySelector('[role=alert]').textContent='반려 사유를 입력하세요.';f.elements.body.focus();return}e.submitter.disabled=true;try{await api.dailyReview(site.code,dailyRecordId,{id:crypto.randomUUID(),candidate_id:candidateId,expected_selection_version:item.selection_version??item.expected_selection_version,raw_result_sha256:item.raw_result_sha256,outcome:'reject',body});d.close();await load()}catch(error){if(error.status===409){d.close();await load();U.toast('일일 분석이 변경되어 최신 자료를 다시 불러왔습니다.')}else{f.querySelector('[role=alert]').textContent=error.message;f.querySelector('button').disabled=false}}};
  }
  function setupReport(){
    $('#report-week').innerHTML=weekOptions();$('#report-week').value=week;$('#report-week').onchange=e=>changeWeek(e.target.value);
    $('.heading a[href="assets/report-source.pdf"]')?.remove();$('#create-report').textContent='초안 PDF 생성 요청';
    $('#create-report').insertAdjacentHTML('afterend','<button class="secondary" id="create-final" disabled>최종 보고서 만들기</button><a class="secondary" id="aws-report-file" hidden target="_blank" rel="noopener">생성된 PDF 열기</a>');
    $('#create-report').onclick=()=>createReport('draft');$('#create-final').onclick=()=>createReport('final');
    if(site.role!=='hq'){$('#create-report').style.display='none';$('#create-final').style.display='none';}
    $('#create-report').title='자료가 부족해도 초안 PDF를 만듭니다. 누락 항목과 DRAFT 표시가 남습니다.';
    $('#create-final').title='필수 자료가 모두 준비되면 최종 PDF를 만듭니다. 본사 승인은 별도 단계입니다.';
    $('.report-index p').innerHTML='사진·작업률 자료가 없는 작업을 확인하고 현장 화면에서 제출하세요.<br><br>필수 자료가 준비되면 최종 보고서를 생성할 수 있습니다.';
  }
  function reportChange(x){
    const work=x.request_type==='work',kind={work:'작업 내용 변경',schedule:'일정 변경',extension:'기간 연장'}[x.request_type]||'기간 연장';
    const status={pending:'승인 대기',accepted:'승인',rejected:'반려'}[x.status]||x.status;
    return '<p><b>'+esc(x.task_name)+'</b><br>'+esc(kind)+' · '+esc(status)+' · '+(x.application_status==='applied'?'적용 완료':'미적용')+'<br>'+esc(work?x.proposed_work:((x.proposed_start||'')+' — '+(x.proposed_finish||'')))+'<br>'+esc(x.reason||'')+'</p>';
  }
  function reportSurfaceReferences(m){
    const refs=m.daily_surface_references||[];
    if(!refs.length)return '';
    return '<section class="report-section" id="surface-references"><h3>AI Vision 표면 관측 (참고)</h3><p>표면 관측은 작업 진척률이 아닙니다. 승인되지 않은 수치는 표시하지 않습니다.</p><div class="report-grid">'+refs.map(ref=>{
      const state=ref.review_state==='rejected'?'반려':ref.selection_state==='finalized'?'참고':'보류 · 참고';
      const scope=ref.measurement_scope==='semantic_detected_surface_union'?'사진에서 감지된 표면':'측정 범위 확인 중';
      const photo=ref.photo_file_id;
      const overlays=[...new Set([...Object.values(ref.surfaces||{}).map(s=>s?.overlay_file_id),...(ref.artifact_files||[]).filter(a=>/overlay/i.test((a?.filename||'')+' '+(a?.artifact_key||''))).map(a=>a.file_id)].filter(Boolean))];
      return '<article class="report-mini"><b>'+esc(ref.date||'')+'</b><p><span>'+esc(state)+'</span></p><p><span>위치</span> · '+esc(ref.location_code||ref.location_id||'—')+'</p><p><span>측정 범위</span> · <span>'+esc(scope)+'</span></p>'+(photo?figure(photo,'분석 원본 사진',ref.date||''):'<p>분석 원본 사진 없음</p>')+overlays.map(id=>figure(id,'AI 분석 오버레이',ref.date||'')).join('')+'</article>';
    }).join('')+'</div></section>';
  }
  function reportDailyPhotos(m){
    const labels={analyzed:'AI 분석 완료',processing:'AI 처리 중',unanalyzed:'AI 미분석',held:'AI 분석 보류',rejected:'AI 분석 반려'};
    const weekdays=['일요일','월요일','화요일','수요일','목요일','금요일','토요일'];
    const rows=m.daily_site_photos||[],refs=m.daily_surface_references||[];
    const start=new Date(m.period_start+'T00:00:00Z');
    if(Number.isNaN(start.getTime()))return '<p class="empty-source">일일 사진 기간을 확인할 수 없습니다.</p>';
    return '<section class="report-section" id="daily-photos"><h3>일일 대표 사진과 AI 분석</h3><p>사진과 AI 분석 상태를 별도로 표시합니다. 표면 관측은 작업 진척률이 아닙니다.</p><div class="report-grid">'+Array.from({length:5},(_,i)=>{
      const day=new Date(start.getTime()+i*86400000),d=day.toISOString().slice(0,10),photo=rows.find(x=>x.date===d);
      const heading='<b>'+esc(d)+' · <span>'+esc(weekdays[day.getUTCDay()])+'</span></b>';
      if(!photo)return '<article class="report-mini">'+heading+'<p>사진 없음</p></article>';
      const source=photo.is_demo?'시연 원본':photo.source==='vision_selected'?'AI 선정 사진':photo.source==='vision_candidate'?'분석 후보 사진':photo.source==='daily_record'?'원본 일일 사진':'일일 사진 · 출처 확인 중';
      const state=labels[photo.analysis_status]||'AI 상태 확인 중';
      const ref=photo.source==='vision_selected'&&photo.analysis_status==='analyzed'&&photo.daily_record_id&&refs.find(r=>r.date===d&&r.daily_record_id===photo.daily_record_id);
      const metrics=ref?Object.entries(ref.surfaces||{}).flatMap(([key,v])=>{
        const value=v?.installed_percent??(typeof v?.installed_fraction==='number'?v.installed_fraction*100:null);
        return !v?.held&&typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=100?[esc(key)+' '+esc(Number(value.toFixed(2)))+'%']:[];
      }):[];
      return '<article class="report-mini">'+heading+figure(photo.file_id,source,photo.captured_at||d)+'<p><span>'+esc(source)+'</span> · <span>'+esc(state)+'</span></p>'+(metrics.length?'<p><span>AI 표면 관측</span> · '+metrics.join(' / ')+'</p>':'')+'</article>';
    }).join('')+'</div></section>';
  }
  const reportText=(ko,en)=>window.AlohaI18n?.locale().startsWith('en')?en:ko;
  async function allReports(code,schedule){
    const first=await api.reports(code,schedule),items=[...first.items];
    let batch=first.items,offset=100;
    while(batch.length===100){
      if(offset>10000)throw Error('보고서 조회 범위가 너무 큽니다.');
      batch=(await api.request(api.schedule(code,schedule)+'/reports?limit=100&offset='+offset)).items;
      items.push(...batch);offset+=100;
    }
    return {...first,items};
  }
  function orderReportPreview(){
    const body=$('#report-body'),overview=body.querySelector(':scope > .report-section'),schedule=body.querySelector('.all-weekly'),status=body.querySelector('#field-results'),change=body.querySelector('#delay-results'),next=body.querySelector('#next-work'),daily=body.querySelector('#daily-photos'),surface=body.querySelector('#surface-references'),note=body.querySelector('.snapshot-note');
    const details=document.createElement('section');details.className='report-section';details.innerHTML='<h3></h3><p>'+reportText('작업별 사진과 검토 결과를 확인하세요.','See task photos and review details.')+'</p><a href="'+reportReviewLink()+'">'+reportText('작업별 검토 보기 →','View task details →')+'</a>';
    const entries=[[overview,'project-overview','01 프로젝트 개요','01 Project overview'],[schedule,'weekly-schedule','02 이번 주 일정','02 This week’s schedule'],[status,'field-results','03 작업 현황','03 Task status'],[change,'delay-results','04 일정·작업 변경 요청','04 Change requests'],[daily,'daily-photos','05 일일 현장 사진','05 Daily site photos'],[surface,'surface-references','05 AI 표면 관측 (참고)','05 AI surface observations'],[details,'task-details','06 작업별 상세','06 Task details'],[next,'next-work','07 다음 주 일정','07 Next week’s plan']];
    for(const [el,id,ko,en] of entries){if(!el)continue;el.id=id;el.querySelector('h3').textContent=reportText(ko,en);body.append(el)}
    if(note)body.append(note);
    body.querySelectorAll(':scope > .report-grid:empty').forEach(el=>el.remove());
    const index=$('.report-index');
    index.innerHTML='<h2>'+reportText('보고서 구성','Report contents')+'</h2>'+entries.filter(([el])=>el).map(([,id,ko,en])=>'<a href="#'+id+'">'+reportText(ko,en)+'</a>').join('')+'<p>'+reportText('PDF는 보고서 워커가 생성하며 본사 승인은 별도 단계입니다.','PDFs are generated by the report worker. Head office approval is a separate step.')+'</p>';
  }
  function renderReport(){
    $('.report-index a[href="#delay-results"]').textContent='일정·작업 변경 요청';
    $('.heading p').textContent='이번 주 작업과 현장 증빙을 모아 보고서를 확인합니다.';
    const m=material,analysed=m.tasks.filter(t=>t.source==='vision'),manager=m.tasks.filter(t=>t.source==='manager'),latest=reports.filter(r=>r.period_start===m.period_start&&r.report_file_id).sort((a,b)=>b.revision-a.revision)[0],photo=m.daily_site_photos.at(-1);
    $('#report-body').innerHTML='<div class="report-kicker"><span>ALO YOGA · '+esc(name(site))+'</span><span class="tag neutral">보고서 자료 미리보기</span></div><h2>제'+week+'주 주간 공사 보고서</h2><div class="report-period">'+esc(m.period_start)+' – '+esc(m.period_end)+'</div><p class="report-intro">간트 작업 '+m.tasks.length+'개 · 현장 일별 사진 '+m.daily_site_photos.length+'장 · 추가 자료 필요 '+m.missing_task_ids.length+'개</p><section class="report-section"><h3>01 이번 주 진행 현황</h3><div class="evidence-strip">'+(photo?.file_id?'<img data-file="'+esc(photo.file_id)+'" alt="이번 주 현장 사진">':'<div class="photo-frame" role="img" aria-label="현장 사진 없음"></div>')+'<div class="evidence-copy"><strong>현장 관측과 증빙</strong><p>비전 분석 작업 '+analysed.length+'개 · 관리자 사진 제출 작업 '+manager.length+'개</p><a href="'+reportReviewLink()+'">작업별 사진·검토 보기 →</a></div></div></section><section class="report-section" id="field-results"><h3>02 현장 제출·검토 결과</h3><div class="report-grid">'+(manager.length?manager.map(t=>'<div class="report-mini"><b>'+esc(t.task_name)+'</b><span>'+t.photos.map(p=>esc(p.progress_percent)+'%').join(' · ')+' · 사진 '+t.photos.length+'장</span><p>'+esc(t.review_complete?'본사 검토 완료':'본사 검토 대기')+'</p></div>').join(''):'<p class="empty-source">이 주차의 관리자 제출 자료가 없습니다.</p>')+'</div></section><div class="report-grid"><section class="report-section" id="delay-results"><h3>03 일정·작업 변경 요청</h3>'+(m.extension_requests.length?m.extension_requests.map(reportChange).join(''):'<p>이 보고 기간의 요청이 없습니다.</p>')+'</section><section class="report-section" id="next-work"><h3>04 다음 주 할 일</h3><ul class="next-list">'+m.next_week_tasks.map(t=>'<li>'+esc(t.task_name)+'</li>').join('')+'</ul></section></div><section class="report-section all-weekly"><h3>05 이번 주 간트 항목</h3><table><thead><tr><th>ID</th><th>작업</th><th>예정 일정</th><th>자료</th></tr></thead><tbody>'+m.tasks.map(t=>'<tr><td>'+esc(t.source_task_id)+'</td><td>'+esc(t.task_name)+'</td><td>'+short(t.planned_start)+'–'+short(t.planned_finish)+'</td><td>'+esc(t.source==='vision'?'비전':t.source==='manager'?'관리자':'누락')+'</td></tr>').join('')+'</tbody></table></section><p class="snapshot-note">이 화면은 보고서 입력 자료 미리보기입니다. PDF는 보고서 워커가 생성하며, 본사 승인 상태는 별도로 관리합니다.</p>';
    $('#report-body').insertAdjacentHTML('beforeend',reportDailyPhotos(m));
    $('#report-body').insertAdjacentHTML('beforeend',reportSurfaceReferences(m));
    orderReportPreview();reportJobs();images($('#report-body'));$('#create-final').disabled=creating||!m.ready_for_final;$('#create-report').disabled=creating;
    const pdfLink=$('#aws-report-file');pdfLink.hidden=!latest||site.role==='viewer';pdfLink.style.display=pdfLink.hidden?'none':'';
    if(latest&&!pdfLink.hidden){pdfLink.removeAttribute('href');const scopeGeneration=generation;fileURL(latest.report_file_id).then(url=>{if(scopeGeneration===generation)pdfLink.href=url}).catch(error);pdfLink.title='선택한 주차에 저장된 최신 '+(latest.mode==='final'?'최종본':'초안')+'을 엽니다. 새로 생성하지 않습니다.';}
    $('#report-state').textContent=site.role==='viewer'?'공정표 조회 연결 · 보고서 생성 권한과 현장 자료는 아직 연결되지 않았습니다.':m.ready_for_final?'최종 보고서 생성 가능 · 생성 후 본사 승인 필요':'자료 부족 · 초안 생성 가능 · 누락 작업 '+m.missing_task_ids.length+'개';
    if(latest)$('#report-state').textContent+=' / 저장된 PDF: '+(latest.mode==='final'?'최종본':'초안')+' · 개정 '+latest.revision+(latest.stale?' · 자료/양식 변경으로 재생성 필요':'');
  }
  async function reportFile(row,download=false,button=null){
    if(!row?.report_file_id||!['hq','field'].includes(site.role))return;
    const g=generation,code=site.code;
    let popup=null;
    if(!download){
      popup=window.open('about:blank','_blank');
      if(!popup){error(Error('팝업을 허용한 뒤 PDF 열기를 다시 눌러 주세요.'));return;}
      popup.opener=null;
    }
    if(button)button.disabled=true;
    try{
      // The existing photo loader owns this authenticated blob URL and revokes it on reset/dispose.
      const url=await fileURL(row.report_file_id,code);
      if(g!==generation){popup?.close();return;}
      if(download){
        const a=document.createElement('a');a.href=url;
        a.download=('ALOHA_'+code+'_'+row.period_start+'_r'+row.revision+'.pdf').replace(/[^A-Za-z0-9_.-]/g,'_');
        document.body.append(a);a.click();a.remove();
      }else if(!popup.closed)popup.location.replace(url);
    }catch(e){popup?.close();if(g===generation)error(e);}
    finally{if(button?.isConnected)button.disabled=false;}
  }
  function reportDecisionActions(row){
    if(site.role!=='hq'||row.status!=='validated'||!row.report_file_id)return '';
    const reason=reportText('자료가 변경되어 승인할 수 없습니다. 새 보고서를 생성하세요.','Data changed. Generate a new report before approval.');
    return '<button type="button" class="primary" data-report-id="'+esc(row.id)+'" data-report-decision="accept" '+(row.stale?'disabled title="'+esc(reason)+'"':'')+'>'+reportText('본사 승인','Approve')+'</button><button type="button" class="secondary" data-report-id="'+esc(row.id)+'" data-report-decision="reject">'+reportText('반려','Reject')+'</button>'+(row.stale?'<small role="status">'+esc(reason)+'</small>':'');
  }
  async function reportDecision(row,outcome){
    if(site.role!=='hq'||!row?.report_file_id||row.status!=='validated'||!['accept','reject'].includes(outcome)||outcome==='accept'&&row.stale)return;
    const code=site.code,schedule=row.schedule_id||activeSchedule,g=generation,reject=outcome==='reject';
    const d=U.dialog(reject?reportText('보고서 반려','Reject report'):reportText('보고서 승인','Approve report'),'<p>'+esc(row.period_start)+' – '+esc(row.period_finish)+' · '+reportText('개정','Revision')+' '+esc(row.revision)+' · '+(row.mode==='final'?reportText('최종본','Final'):reportText('초안','Draft'))+'</p><form class="live-form"><label>'+ (reject?reportText('반려 사유 (필수)','Reason for rejection (required)'):reportText('승인 사유 (선택)','Approval reason (optional)'))+'<textarea name="body" maxlength="4000" '+(reject?'required':'')+'></textarea></label><p role="status"></p><p role="alert"></p><button type="submit" class="primary" '+(reject?'':'disabled')+'>'+(reject?reportText('반려 확정','Confirm rejection'):reportText('승인 확정','Confirm approval'))+'</button></form>');
    const form=d.el.querySelector('form'),button=form.querySelector('button[type=submit]'),status=form.querySelector('[role=status]'),alert=form.querySelector('[role=alert]');
    let allowed=reject,busy=false,payload;
    form.onsubmit=async event=>{
      event.preventDefault();if(busy||!allowed||!d.el.isConnected)return;
      if(g!==generation||site.code!==code){d.close();return;}
      const body=form.elements.body.value.trim();
      if(reject&&!body){alert.textContent=reportText('반려 사유를 입력하세요.','Enter a reason for rejection.');form.elements.body.focus();return;}
      if(!payload||payload.body!==body)payload={id:crypto.randomUUID(),outcome,body};
      busy=true;button.disabled=true;alert.textContent='';
      try{
        await api.decideReport(code,row.id,payload);
        if(d.el.isConnected)d.close();api.invalidate?.();
        if(g===generation){const latest=(await allReports(code,schedule)).items;if(g===generation){reports=latest;reportJobs();}}
      }catch(e){
        if(d.el.isConnected){alert.textContent=e.message;if(e.status===409)allowed=false;}else error(e);
      }finally{busy=false;if(d.el.isConnected)button.disabled=!allowed;}
    };
    if(reject)return;
    status.textContent=reportText('이 보고서의 최신 승인 조건을 확인하는 중…','Checking this report’s approval requirements…');
    try{
      api.invalidate?.();
      const [input,list]=await Promise.all([api.reportInput(code,schedule,row.period_start,row.schedule_basis||'period_end'),allReports(code,schedule)]);
      if(!d.el.isConnected)return;if(g!==generation||site.code!==code){d.close();return;}
      const latest=list.items.find(item=>item.id===row.id);
      if(!latest||latest.status!=='validated'||!latest.report_file_id)status.textContent=reportText('보고서 상태가 변경되었습니다. 목록을 새로고침하세요.','Report status changed. Refresh the report list.');
      else if(latest.stale)status.textContent=reportText('자료가 변경되어 승인할 수 없습니다. 새 보고서를 생성하세요.','Data changed. Generate a new report before approval.');
      else if(!input.ready_for_approval)status.textContent=reportText('미검토 작업 또는 부족한 자료가 있습니다. 작업 검토·보완 후 새 보고서를 생성하세요.','Some tasks or evidence need review. Review them and generate a new report.');
      else{allowed=true;status.textContent=reportText('승인 조건 확인 완료. 위 개정의 PDF를 확인한 뒤 승인을 확정하세요.','Approval requirements checked. Review this revision’s PDF before confirming approval.');}
    }catch(e){if(d.el.isConnected)alert.textContent=e.message;}
    if(d.el.isConnected)button.disabled=!allowed;
  }
  function reportJobs(){
    let host=$('#report-jobs');if(!host){host=document.createElement('section');host.id='report-jobs';host.className='report-jobs';const anchor=$('#report-state');(anchor.closest('.report-toolbar')||anchor).after(host)}
    const relevant=reports.filter(r=>!r.schedule_id||r.schedule_id===activeSchedule),groups=new Map();
    for(let n=1;n<=weekCount();n++){const date=weekStart(n);groups.set(date,{week:n,date,rows:[]})}
    for(const row of relevant){if(!row.period_start)continue;if(!groups.has(row.period_start)){const n=(Date.parse(row.period_start)-Date.parse(activeOrigin))/(7*day)+1;groups.set(row.period_start,{week:Number.isInteger(n)&&n>0?n:null,date:row.period_start,rows:[]})}groups.get(row.period_start).rows.push(row)}
    const stateLabel=r=>r.report_file_id?(r.status==='failed'?reportText('본사 반려','Rejected'):r.stale?reportText('자료 변경 · 재생성 필요','Data changed · regenerate'):r.status==='approved'?reportText('본사 승인 완료','Approved'):reportText('PDF 생성 완료 · 본사 승인 대기','PDF ready · awaiting approval')):r.status==='failed'?reportText('생성 실패','Generation failed'):r.generation_state==='processing'?reportText('보고서 워커 처리 중','Processing'):reportText('보고서 생성 대기','Queued');
    const actions=r=>r?.report_file_id&&['hq','field'].includes(site.role)?'<div class="report-job-actions"><button type="button" class="secondary" data-report-open="'+esc(r.id)+'">'+reportText('PDF 열기','Open PDF')+'</button><button type="button" class="secondary" data-report-download="'+esc(r.id)+'">'+reportText('PDF 다운로드','Download PDF')+'</button>'+reportDecisionActions(r)+'</div>':'';
    const item=r=>'<div class="report-history-row"><div class="report-job-info"><span>'+esc(r.mode==='final'?reportText('최종본','Final'):reportText('초안','Draft'))+' · '+reportText('개정','Revision')+' '+esc(r.revision)+'</span><small>'+esc(r.generated_at?stamp(r.generated_at):'—')+'</small><strong>'+esc(stateLabel(r))+'</strong></div>'+actions(r)+'</div>';
    host.innerHTML='<div class="report-week-heading"><div><h3>'+reportText('주차별 보고서','Weekly reports')+'</h3><p>'+reportText('주차별 최신 PDF와 개정 이력을 확인하세요.','Find the latest PDF and revision history by week.')+'</p></div><div class="report-week-controls"><button type="button" class="secondary" id="toggle-reports" aria-controls="report-week-grid" aria-expanded="'+!reportListCollapsed+'">'+(reportListCollapsed?reportText('목록 펼치기','Expand list'):reportText('목록 접기','Collapse list'))+'</button><button class="secondary" id="refresh-reports">'+reportText('상태 새로고침','Refresh status')+'</button></div></div><div class="report-week-grid" id="report-week-grid"'+(reportListCollapsed?' hidden':'')+'> '+[...groups.values()].sort((a,b)=>a.date.localeCompare(b.date)).map(group=>{
      const rows=group.rows.sort((a,b)=>b.revision-a.revision),latest=rows[0],file=rows.find(r=>r.report_file_id),end=iso(Date.parse(group.date)+6*day),title=group.week?(reportText('제','Week ')+group.week+reportText('주','')):reportText('기간','Period');
      return '<article class="report-week-card'+(group.date===start()?' is-selected':'')+'"><div class="report-week-card-head"><strong>'+esc(title)+'</strong>'+(group.week?'<button type="button" class="report-week-select" data-report-week="'+group.week+'" '+(creating?'disabled':'')+'>'+reportText('미리보기','Preview')+' →</button>':'')+'</div><small>'+esc(group.date)+' – '+esc(end)+'</small>'+(latest?'<p class="report-week-status">'+esc(stateLabel(latest))+'</p>'+(file&&file.id!==latest.id?'<p class="report-week-note">'+reportText('아래 파일은 이전 개정입니다.','The available PDF is an earlier revision.')+'</p>':'')+actions(file)+'<button type="button" class="secondary" data-report-history="'+esc(group.date)+'" aria-haspopup="dialog">'+reportText('개정 이력','Revision history')+' '+rows.length+reportText('건','')+'</button>':'<p class="report-week-empty">'+reportText('생성된 보고서 없음','No report generated')+'</p>')+'</article>';
    }).join('')+'</div>';
    if(reportPollTimer){clearTimeout(reportPollTimer);reportPollTimer=null}
    if(relevant.some(r=>r.status==='pending'&&!r.report_file_id)&&!creating){const g=generation;reportPollTimer=setTimeout(async()=>{reportPollTimer=null;if(g!==generation||document.visibilityState==='hidden')return;try{api.invalidate();reports=(await allReports(site.code,activeSchedule)).items;if(g===generation)renderReport()}catch(e){state(e.message,true)}},5000)}
    $('#toggle-reports').onclick=()=>{reportListCollapsed=!reportListCollapsed;$('#report-week-grid').hidden=reportListCollapsed;const toggle=$('#toggle-reports');toggle.setAttribute('aria-expanded',String(!reportListCollapsed));toggle.textContent=reportListCollapsed?reportText('목록 펼치기','Expand list'):reportText('목록 접기','Collapse list')};
    $('#refresh-reports').onclick=async()=>{api.invalidate();await load()};
    host.querySelectorAll('[data-report-week]').forEach(b=>b.onclick=()=>changeWeek(b.dataset.reportWeek));
    const bindActions=root=>{
      root.querySelectorAll('[data-report-open],[data-report-download]').forEach(b=>b.onclick=()=>reportFile(relevant.find(r=>r.id===(b.dataset.reportOpen||b.dataset.reportDownload)),!!b.dataset.reportDownload,b));
      root.querySelectorAll('[data-report-decision]').forEach(button=>button.onclick=()=>reportDecision(relevant.find(row=>row.id===button.dataset.reportId),button.dataset.reportDecision));
    };
    bindActions(host);
    host.querySelectorAll('[data-report-history]').forEach(button=>button.onclick=()=>{
      const group=groups.get(button.dataset.reportHistory);if(!group)return;
      const title=group.week?reportText('제','Week ')+group.week+reportText('주',''):group.date;
      const d=U.dialog(reportText('개정 이력','Revision history')+' · '+title,'<p>'+esc(group.date)+' – '+esc(iso(Date.parse(group.date)+6*day))+'</p>'+group.rows.map(item).join(''),{wide:true});
      bindActions(d.el);
    });
  }
  async function createReport(mode){
    if(creating||!material||site.role!=='hq')return;creating=true;$('#report-week').disabled=true;$('#create-report').disabled=true;$('#create-final').disabled=true;$('#report-state').textContent='보고서 생성 요청 중…';
    api.invalidate?.();
    try{const code=site.code,schedule=activeSchedule,job=await api.createReport(code,schedule,{id:crypto.randomUUID(),week_start:start(),mode,schedule_basis:'latest_approved'});const deadline=Date.now()+120000;let finished=false;while(Date.now()<deadline){await new Promise(resolve=>setTimeout(resolve,3000));if(site.code!==code||activeSchedule!==schedule)return;$('#report-state').textContent='보고서 워커 처리 중…';api.invalidate?.();const result=await api.reports(code,schedule),row=result.items.find(x=>x.id===job.id);if(row?.status==='failed')throw Error('보고서 생성에 실패했습니다. 작업 기록을 확인하세요.');if(row?.report_file_id){finished=true;break}}api.invalidate?.();await load();if(!finished)$('#report-state').textContent='보고서 생성 요청이 접수되었습니다. 아직 처리 중이므로 잠시 후 새로고침하세요.'}catch(e){$('#report-state').textContent=e.message;error(e)}finally{creating=false;$('#report-week').disabled=false;$('#create-report').disabled=false;$('#create-final').disabled=!material?.ready_for_final}
  }
  document.addEventListener('aloha:language-changed',()=>{if(page==='report'&&material)renderReport()});
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'){preload.cancel();if(reportPollTimer){clearTimeout(reportPollTimer);reportPollTimer=null}if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}return}if(page==='report'&&!creating)reportJobs();const current=all.find(t=>t.id===selected);if(page==='review'&&selected&&current?.processing_route==='ai')detail(selected,$('#detail'))});window.addEventListener('pagehide',()=>{preload.cancel();if(reportPollTimer)clearTimeout(reportPollTimer);if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}closePhoto?.();photos?.dispose()});
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  startPage();
})();
