/* Live data bindings for the original FE templates; never replaces the page shell. */
(() => {
  const $=s=>document.querySelector(s),esc=window.ALOHA.esc,U=window.DemoUI,DailyPhoto=window.AWSDailyPhoto;
  let params=new URLSearchParams(location.search),path=location.pathname;
  let explicitScope=params.has('scope');
  let page=path.includes('00-site')?'gantt':path.includes('01-hq')?'review':path.includes('03-weekly')?'report':'home';
  const titles={home:'매장 공사 현황',gantt:'간트 일정',review:'작업별 검토',report:'주간 보고서'};
  const labels={planned:'자료 대기',ai_observing:'AI 관측 대기',field_confirmation_required:'현장 확인 필요',rejected:'반려 · 재제출 필요',confirmed:'완료 확인',accepted:'진행 보고 수락',review_pending:'증빙 검토 대기',completion_requested:'완료 확인 요청',observation_review_pending:'AI 관측 검토 대기',ai_observation_accepted:'AI 관측 수락'};
  const eventLabels={submission:'현장 제출',resubmission:'현장 재제출',review_accept:'증빙·관측 수락',review_reject:'반려',completion_confirm:'완료 확인',schedule_apply:'승인 일정 적용',request_submit:'변경 요청',request_accept:'요청 수락',request_reject:'요청 반려'};
  let requestedSite=params.get('site'),requestedWeek=Number(params.get('week'));
  let hasLinkedWeek=Number.isInteger(requestedWeek)&&requestedWeek>=1&&requestedWeek<=52;
  let api,session,site,sites=[],actions,week=hasLinkedWeek?requestedWeek:AWSConnection.week(),tasks=[],all=[],material,requests=[],reports=[],dailyItems=[],dailyError='';
  let selected=params.get('task'),full=false,scope=['week','completed','pending','all'].includes(params.get('scope'))?params.get('scope'):page==='review'?'pending':'week',analysisView='analysis',filter=['schedule','review','done'].includes(params.get('filter'))?params.get('filter'):'all',generation=0,detailGeneration=0,detailPollTimer=null,reportPollTimer=null,creating=false,reportListCollapsed=true;
  let reviewRange=['all','current','custom'].includes(params.get('range'))?params.get('range'):params.get('range')==='week'||scope==='week'?'custom':'all';
  let reviewLaneFilter=params.get('lane')==='returned'?'returned':'needs';
  let chosenSite=requestedSite||'brea',chatReady=false;
  let storeGeneration=0,storeScope={ready:false,connected:true},loadedWeek;
  const storeViews=new Map();
  let pendingStore=null,homeRendered=null,lifecycleStamp="";
  let activeSchedule,activeOrigin='2025-01-06';
  const chatChanged=()=>{window.AlohaPunchIntegration?.update({api,site,role:session?.role,ready:chatReady,page,tasks:all,tasksComplete:all.length<100,scheduleId:activeSchedule});window.dispatchEvent(new Event('aloha:context-changed'));};
  window.AWSChatContext=()=>page==='home'&&(chosenSite!=='brea'||storeScope.sourceOnly)?{...storeScope,selected:chosenSite,week}:{api,site,schedule:activeSchedule,role:site?.role||'hq',page:page==='gantt'?'schedule':page,mode:params.get('mode')||'aws',week,start:start(),selected:page==='home'?chosenSite:selected,ready:chatReady,connected:true,name:page==='home'?window.ALOHA_SITE_CATALOG.find(s=>s.id===chosenSite)?.name:site?siteTitle():''};
  const aliasDefault=()=>{const current=sites.find(s=>s.code===session?.site_code),realBrea=sites.some(s=>s.code==='brea');return session?.role!=='field'&&current&&(current.deletion_requested_at||current.lifecycle_status==='closed'||current.code==='brea-weekly-test-20261109'&&realBrea)?'':session?.site_code};
  const activeSite=s=>s&&!s.deletion_requested_at&&s.lifecycle_status!=='closed';
  const homeSite=preferred=>{const current=AWSStoreChat.match(preferred,sites,aliasDefault());return activeSite(current)?preferred:sites.find(s=>s.code===session?.site_code&&activeSite(s))?.code||sites.find(activeSite)?.code||''};
  const catalogue=()=>AWSStoreChat.catalogue(window.ALOHA_SITE_CATALOG,sites,aliasDefault()).filter(s=>{const row=AWSStoreChat.match(s.id,sites,aliasDefault());return row&&!row.deletion_requested_at}).filter(s=>session?.role!=='field'||AWSStoreChat.match(s.id,sites,aliasDefault())).map(s=>{const record=AWSStoreChat.match(s.id,sites,aliasDefault());return {...s,name_default:s.name,name:AWSStoreChat.displayName(s,window.AlohaI18n?.locale?.()),lifecycle_status:record?.lifecycle_status||'active',count:record?.pending_actions?.task_count??record?.pending_actions?.total??0,pendingBreakdown:record?.pending_actions?.breakdown,progressSummary:record?.progress_summary,actionsKnown:record?.pending_actions!=null}});
  let photos, photoScope=0, closePhoto=null,noticeCleanup=null;
  let reviewRefreshing=false,reviewRefreshTimer=null,reviewRefreshStopped=false;
  let overviewRefreshing=false,overviewTimer=null,overviewStopped=false;
  const day=86400000;
  const iso=n=>new Date(n).toISOString().slice(0,10),weekStart=n=>iso(Date.parse(activeOrigin)+(n-1)*7*day),start=()=>weekStart(week),finish=()=>iso(Date.parse(start())+6*day);
  const short=d=>String(d||'').slice(5).replace('-','.'),name=s=>s.code==='brea-weekly-test-20261109'?'브레아 · 테스트':s.name;
  const link=(file,task,store=chosenSite)=>{
    if(session?.role==='field'){
      if(['index.html','01-hq-review.html'].includes(file))file='02-field-submission.html';
      if(!sites.some(s=>s.code===store))store=site?.code||session.site_code;
    }
    if(file==='index.html'&&session?.role!=='field'&&sites.length)store=homeSite(store);
    return file+'?mode='+(file.startsWith('03-')?'api':'aws')+'&week='+week+(store?'&site='+encodeURIComponent(store):'')+(task?'&task='+encodeURIComponent(task):'');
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
  const tag=t=>{const returned=page==='review'&&AWSView.reviewLane(t,requests)==='returned';return '<span class="task-statuses">'+AWSView.statusLabels(t,requests).map((label,index)=>'<span class="tag group-'+AWSView.group(t,requests)+(returned?' review-returned':'')+'">'+esc(returned&&index===0?'반려 대기':label)+'</span>').join('')+'</span>'};
  const sourceChip=t=>'<span class="review-source-chip '+AWSView.source(t)+'">'+(AWSView.source(t)==='ai'?'AI 관측':'현장 증빙')+'</span>';
  const siteTitle=()=>site.code==='brea-weekly-test-20261109'?'브레아 매장':((catalogue().find(s=>s.id===chosenSite)?.name||site.name).replace(/ 매장$/,'')+' 매장');
  const weekCount=()=>Math.max(week,Math.floor((Date.parse(all.map(t=>t.planned_finish).sort().at(-1)||start())-Date.parse(activeOrigin))/(7*day))+1);
  const pending=t=>AlohaTaskSummary.pending(t,requests);
  const preload=AlohaTaskPreload.create();
  const detailWeek=()=>['completed','pending','all'].includes(scope)?'':start();
  const preloadTask=t=>Promise.all([api.taskDetail(site.code,activeSchedule,t.id,detailWeek()),api.history(site.code,activeSchedule,t.id),...(page==='review'&&t.processing_route==='ai'?[api.reportInput(site.code,activeSchedule,start()),loadTaskVisionRecords(t)]:[])]);
  function warmTasks(rows){photos?.warm(site.code,rows.map(photoFor));preload.run(rows,preloadTask)}
  function warmHomePhotos(){const c=chosenSite==='brea'?{code:site.code,rows:tasks,daily:dailyItems,start:start(),end:finish()}:{code:storeScope.site?.code,rows:storeScope.tasks||[],daily:storeScope.dailyItems||[],start:storeScope.start,end:storeScope.end};if(c.code)photos?.warm(c.code,c.rows.map(t=>t.latest_submission?.files?.[0]?.id||DailyPhoto.forTask(t,c.daily,c)))}
  function homeHint(rows,weekly,changes=requests){const n=AlohaTaskSummary.summarize(rows,changes);return '<span>이번 주 '+weekly.length+'개 작업</span><span>지금까지 진행 '+n.progressed+'개 · 완료 확인 '+n.confirmed+'개</span><a href="'+link('01-hq-review.html')+'&scope=pending">확인 필요 '+n.pending+'개 →</a>'}
  function state(message,error=false){const e=$('#live-state');if(e){e.textContent=message;e.dataset.error=String(error)}}
  const error=e=>{if(e?.name==='AbortError')return;state(e.message||String(e),true);U.toast(e.message||String(e))};
  function stamp(value,timeZone=site.timezone){if(!value)return '—';try{return new Intl.DateTimeFormat('ko-KR',{timeZone,dateStyle:'medium',timeStyle:'short'}).format(new Date(value))}catch{return value}}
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
  function images(root=document,siteCode=site.code){root.querySelectorAll('img[data-file]').forEach(img=>image(img.dataset.file,img,siteCode))}
  const figure=(id,title,date='')=>'<figure class="photo"><img data-file="'+esc(id)+'" alt="'+esc(title)+'"><figcaption><strong>'+esc(title)+'</strong><span>'+esc(date)+'</span></figcaption></figure>';
  const dailyId=d=>d?.daily_record_id||d?.daily_id||d?.id;
  const dailyCandidateId=d=>d?.candidate_id||d?.recommendation_candidate_id||d?.selected_candidate_id;
  const dailyReviewState=d=>d?.review_state==='rejected'?'rejected':d?.review_state==='auto_valid'?'auto_valid':'not_reviewed';
  const dailyReviewLabel=s=>s==='rejected'?'반려 · 집계 제외':s==='auto_valid'?'자동 유효':'검토 전';
  const dailyPercent=value=>Number.isFinite(value)?(value*100).toFixed(2)+'%':'—';
  const dailySurfaceRows=d=>{
    const source=d?.surface_measurements||{};
    const rows=Array.isArray(source)?Object.fromEntries(source.map(x=>[x.surface||x.surface_key||x.target_key,x])):source;
    return ['wall','ceiling','floor'].map(key=>{
      const x=rows[key]||{},percent=x.installed_percent,effectivePercent=x.effective_installed_percent;
      const original=x.original_installed_fraction??x.raw_installed_fraction??x.installed_fraction??(Number.isFinite(percent)?percent/100:null);
      const effective=x.effective_installed_fraction??(Number.isFinite(effectivePercent)?effectivePercent/100:null);
      const status=x.status||x.state||(Number.isFinite(effective)?'valid':'held');
      return {key,original,effective:dailyReviewState(d)==='rejected'?null:effective,status,held:x.held===true||['held','unsupported'].includes(status),overlayFileId:x.overlay_file_id,reasons:x.reasons||[]};
    });
  };
  const canReviewDaily=()=>['hq','admin'].includes(site?.role)||site?.abilities?.daily_record_review===true||site?.permissions?.includes?.('daily_record_review');
  const visionDay=value=>{
    if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
    const n=Date.parse(value+'T00:00:00Z');return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===value?n:null;
  };
  function taskVisionRange(task={}){
    const progress=typeof ganttProgress==='function'?ganttProgress():{};
    const from=task.actual_start||task.effective_start||task.planned_start||(typeof start==='function'?start():''),origin=typeof activeOrigin==='string'&&visionDay(activeOrigin)!==null?activeOrigin:from;
    const reference=task.ai_review?.progress_reference_date||(typeof material==='object'?material?.report_reference_date:null)||progress.date||(typeof finish==='function'?finish():'');
    const monitoring=task.ai_review?.monitoring,stop=monitoring?.state==='awaiting_hq'?monitoring.stopped_on:null;
    return {date_from:origin<from?origin:from,date_to:visionDay(stop)!==null&&stop<=reference?stop:reference};
  }
  async function loadTaskVisionRecords(task,range=taskVisionRange(task)){
    const from=visionDay(range.date_from),to=visionDay(range.date_to),client=api,code=site.code,schedule=activeSchedule;
    if(from===null||to===null||to<from)return {items:[]};
    const items=new Map();
    for(let cursor=from;cursor<=to;cursor+=31*86400000){
      const filters={schedule_id:schedule,task_id:task.id,date_from:new Date(cursor).toISOString().slice(0,10),date_to:new Date(Math.min(to,cursor+30*86400000)).toISOString().slice(0,10),limit:100,...(['hq','field'].includes(site.role)?{include_comparison:true}:{})};
      let offset=0;
      while(true){
        const page=await client.dailyRecords(code,{...filters,...(offset?{offset}:{})}),rows=page.items||[];
        rows.forEach(item=>items.set(dailyId(item),item));offset+=rows.length;
        if(!rows.length||offset>=(page.total??rows.length))break;
      }
    }
    return {items:[...items.values()]};
  }
  function visionSeriesItems(series,task={},dailyItems=[]){
    const wanted=task.surface_type,items=[];
    if(!['wall','ceiling','floor'].includes(wanted))return items;
    for(const group of series||[]){
      if(group.region!==wanted||!group.location_id||!group.view_key)continue;
      for(const obs of group.observations||[]){
        if(obs.official_verified!==true||obs.selection_state!=='finalized'||visionDay(obs.date)===null||
          !['photo_file_id','candidate_id','projection_file_id','model_version_id','model_fingerprint'].every(key=>typeof obs[key]==='string'&&obs[key])||
          !/^[a-f0-9]{64}$/i.test(obs.model_fingerprint)||obs.review_state==='rejected')continue;
        const same=dailyItems.find(d=>dailyCandidateId(d)===obs.candidate_id&&
          (d.selected_photo_download_url||d.recommendation_photo_download_url||'').split('?')[0].split('/').at(-1)===obs.photo_file_id&&
          (d.result_download_url||d.recommendation_result_download_url||'').split('?')[0].split('/').at(-1)===obs.projection_file_id);
        const existing=new Set((same?.comparison_measurements||[]).map(m=>m.target_key));
        const measurements=Object.entries(obs.values||{}).filter(([key,n])=>key&&Number.isFinite(n)&&n>=0&&n<=100&&!existing.has(key)).map(([target_key,n])=>({
          measurement_scope:'fixed_target_roi',surface_type:wanted,target_key,original_installed_fraction:n/100,effective_installed_fraction:n/100,
          held:false,status:'estimated',baseline_eligible:true,
          overlay_file_id:Object.keys(obs.values).length===1?obs.overlay_file_id:null,
        }));
        if(!measurements.length)continue;
        const completeContext=typeof obs.mapping_id==='string'&&obs.mapping_id&&/^[a-f0-9]{64}$/i.test(obs.roi_fingerprint||'');
        const context=same?.comparison_context_key||'report-roi:'+JSON.stringify([task.id,wanted,group.location_id,group.view_key,obs.model_version_id,obs.model_fingerprint,
          ...(completeContext?[obs.mapping_id,obs.roi_fingerprint]:[obs.candidate_id,obs.date])]);
        items.push({daily_record_id:'report-roi:'+obs.candidate_id+':'+obs.date,observation_date:obs.date,captured_at:obs.captured_at,
          analyzed_at:obs.analyzed_at,selected_candidate_is_official:true,display_phase:'official',review_state:'auto_valid',
          comparison_context_key:context,comparison_limited_context:!same?.comparison_context_key&&!completeContext,
          comparison_measurements:measurements,can_review:false,selected_photo_download_url:'/files/'+obs.photo_file_id});
      }
    }
    return items;
  }
  function visionCompareGroups(items,surfaceType,task={}){
    const range=taskVisionRange(task),taskStart=task.actual_start||task.effective_start||task.planned_start||range.date_from,groups=new Map();
    const wanted=surfaceType||task.surface_type;
    if(!['wall','ceiling','floor'].includes(wanted))return [];
    for(const d of items){
      const day=d.observation_date;if(visionDay(day)===null||range.date_from&&day<range.date_from||range.date_to&&day>range.date_to)continue;
      const sources=d.surface_measurements||d.quality_summary?.surface_measurements||d.surface_stats||{},measurements=[];
      const hasSurface=Array.isArray(sources)?sources.some(x=>x.surface===wanted):Object.hasOwn(sources,wanted);
      if(d.comparison_unavailable_reason||hasSurface){
        measurements.push({...dailySurfaceRows(d).find(x=>x.key===wanted),measurementScope:'semantic_detected_surface_union',targetKey:null});
      }
      for(const m of d.comparison_measurements||[]){
        if(m.measurement_scope!=='fixed_target_roi'||m.surface_type!==wanted||typeof m.target_key!=='string'||!m.target_key)continue;
        measurements.push({key:wanted,original:m.original_installed_fraction,effective:m.effective_installed_fraction,held:m.held!==false,
          status:m.status,overlayFileId:m.overlay_file_id,measurementScope:'fixed_target_roi',targetKey:m.target_key,baselineEligible:m.baseline_eligible===true});
      }
      for(const surface of measurements){
        const beforeTask=d.pre_task_comparison===true||day<taskStart;
        const official=!beforeTask&&!d.comparison_only&&d.selected_candidate_is_official===true&&d.display_phase==='official'&&dailyReviewState(d)!=='rejected'&&!surface.held&&Number.isFinite(surface.effective)&&surface.effective>=0&&surface.effective<=1;
        const raw=official?surface.effective:surface.original,value=dailyReviewState(d)!=='rejected'&&Number.isFinite(raw)&&raw>=0&&raw<=1?raw:null;
        const url=d.selected_photo_download_url||d.recommendation_photo_download_url,photoId=url?.split('?')[0].split('/').at(-1);
        const baseKey=d.comparison_context_key||'unlinked:'+dailyId(d),key=surface.targetKey?baseKey+JSON.stringify(['roi',surface.targetKey]):baseKey;
        const rawRows=d.quality_summary?.surface_measurements,rawSurface=Array.isArray(rawRows)?rawRows.find(x=>x.surface===surface.key):rawRows?.[surface.key];
        const baselineQuality=surface.targetKey?surface.baselineEligible:!surface.held||rawSurface?.held===false&&rawSurface.status==='estimated'&&!(rawSurface.reasons||[]).length;
        const usableBaseline=!!(d.comparison_context_key&&photoId&&!d.comparison_unavailable_reason&&Number.isFinite(value)&&baselineQuality);
        const row={day,d,surface,official,beforeTask,value,photoId,usableBaseline,measurementScope:surface.measurementScope,targetKey:surface.targetKey,overlayId:surface.overlayFileId,delta:null};
        if(!groups.has(key))groups.set(key,[]);groups.get(key).push(row);
      }
    }
    return [...groups].map(([key,rows])=>{
      rows.sort((a,b)=>a.day.localeCompare(b.day)||String(a.d.captured_at||'').localeCompare(String(b.d.captured_at||'')));
      const low=rows.findLastIndex(row=>row.usableBaseline&&row.value<=.05),firstTask=rows.findIndex(row=>row.day>=taskStart);
      if(firstTask<0)return null;
      rows=rows.slice(low>=0?low:firstTask);
      rows.forEach((row,i)=>{const prev=rows[i-1];if(prev&&visionDay(row.day)-visionDay(prev.day)===86400000&&Number.isFinite(prev.value)&&Number.isFinite(row.value)){row.delta=(row.value-prev.value)*100;row.deltaOfficial=row.official&&prev.official}});
      return {key,rows,before:rows[0],after:rows.at(-1),baselineFound:low>=0,measurementScope:rows[0].measurementScope,targetKey:rows[0].targetKey};
    }).filter(Boolean);
  }
  function visionTrend(rows,text){
    const span=visionDay(rows.at(-1).day)-visionDay(rows[0].day),width=Math.max(520,span/86400000*72+96);
    const x=row=>52+(span?(visionDay(row.day)-visionDay(rows[0].day))/span:0)*(width-80),y=row=>166-row.value*140;
    const grid=[0,50,100].map(n=>'<line class="trend-grid" x1="52" y1="'+(166-n*1.4)+'" x2="'+(width-28)+'" y2="'+(166-n*1.4)+'"/><text class="trend-axis" x="40" y="'+(170-n*1.4)+'" text-anchor="end">'+n+'%</text>').join('');
    const lines=rows.map((row,i)=>{const prev=rows[i-1];return prev&&Number.isFinite(prev.value)&&Number.isFinite(row.value)&&visionDay(row.day)-visionDay(prev.day)===86400000?'<line class="trend-segment '+(row.official&&prev.official?'official':'reference')+'" data-from="'+prev.day+'" data-to="'+row.day+'" x1="'+x(prev)+'" y1="'+y(prev)+'" x2="'+x(row)+'" y2="'+y(row)+'"/>':''}).join('');
    const dots=rows.map(row=>(Number.isFinite(row.value)?'<g data-date="'+row.day+'" data-value="'+(row.value*100).toFixed(2)+'"><circle class="trend-point '+(row.official?'official':'reference')+'" cx="'+x(row)+'" cy="'+y(row)+'" r="4"/><text class="trend-value" x="'+x(row)+'" y="'+(y(row)-12)+'" text-anchor="middle">'+(row.value*100).toFixed(2)+'%</text></g>':'')+'<text class="trend-axis" x="'+x(row)+'" y="195" text-anchor="middle">'+row.day.slice(5)+'</text>').join('');
    return '<section class="vision-trend"><h4>'+text('비포부터 설치율 변화','Installed surface since before')+'</h4><div class="vision-trend-scroll" tabindex="0" role="region" aria-label="'+text('설치율 변화 그래프 · 좌우 스크롤','Installed surface trend · scroll horizontally')+'"><svg width="'+width+'" height="215" viewBox="0 0 '+width+' 215" role="img" aria-label="'+text('날짜별 실제 측정값. 상세 수치는 아래 표에 있습니다.','Actual daily measurements. Detailed values are in the table below.')+'">'+grid+lines+dots+'</svg></div><p class="detail-note">'+text('● 공식 분석 · ○ 검토용 · 관측이 없는 날짜는 선을 연결하지 않습니다.','● Official · ○ Reference · Lines stop at missing dates.')+'</p></section>';
  }
  function visionDailyPanel(items,loadError='',surfaceType='',task={}){
    const text=typeof reportText==='function'?reportText:ko=>ko;
    const reasonLabels={installed_80:text('설치율 80% 이상','Installed surface at least 80%'),finish_due:text('계획 종료 하루 전 도달 · 기한 경과 포함','Within one day of the planned finish or overdue'),stalled_90:text('설치율 90% 이상 · 전일 대비 변화 없음','At least 90% installed with no change since the prior day')};
    const reasons=task.ai_review?.required?(task.ai_review.reasons||[]).map(key=>reasonLabels[key]).filter(Boolean):[];
    const monitoring=task.ai_review?.monitoring;
    const monitoringNote=monitoring?.state==='awaiting_hq'&&!task.ai_review?.suppressed_by?'<p class="detail-note" data-ai-monitor-paused>'+text('추가 자동 체크 중지 · 본사 확인 대기','Additional automatic checks paused · Awaiting HQ review')+' · '+esc(monitoring.stopped_on)+' · '+(monitoring.reason==='reached_97'?text('설치율 97% 이상','At least 97% installed'):text('90% 이상에서 추가 3일 관측 · 변동폭 2%p 이내','Three additional observation days above 90% · Range within 2 percentage points'))+'</p>':'';
    const heading='<h3>'+text('AI 관측 · 비포·애프터','AI observations · Before / After')+'</h3>'+(reasons.length?'<p class="ai-review-reasons">'+text('확인 필요','Needs review')+' · '+reasons.join(' · ')+'</p>':'')+monitoringNote;
    if(!['wall','ceiling','floor'].includes(surfaceType||task.surface_type))return '<section class="vision-daily">'+heading+'<p role="status">'+text('작업의 벽·천장·바닥 분류를 먼저 확인해 주세요.','Confirm the task surface classification: wall, ceiling or floor.')+'</p></section>';
    const groups=visionCompareGroups(items,surfaceType,task);
    if(loadError&&!groups.length)return '<section class="vision-daily">'+heading+'<p role="status">'+esc(loadError)+'</p></section>';
    if(!groups.length)return '<section class="vision-daily">'+heading+'<p>'+text('작업 시작 이후 등록된 사진이 없습니다.','No photos have been received since this task started.')+'</p></section>';
    const change=n=>Number.isFinite(n)?(n>0?'+':'')+n.toFixed(2)+'%p':'—';
    const state=row=>dailyReviewState(row.d)==='rejected'?text('반려 · 집계 제외','Rejected / Excluded'):row.d.comparison_unavailable_reason==='retention_expired'?text('보관 기간 만료','Retention expired'):row.beforeTask?text('착수 전 비교용','Pre-start reference'):row.official?text('공식 분석','Official analysis'):row.d.display_phase==='provisional'?text(row.d.recommendation_is_provisional?'임시 추천 · 처리 중':'사진 접수·분석 중','Processing'):text('검토용 · 확정 전','For review / Unconfirmed');
    const imageCard=(row,before,overlay=false)=>{
      const label=before?text('비포','Before'):text('애프터','After'),id=overlay?row.overlayId:row.photoId;
      const times=overlay?'':'<div class="vision-photo-times"><span>'+text('촬영 시각','Captured')+' <time>'+esc(row.d.captured_at?stamp(row.d.captured_at):text('확인 중','Pending'))+'</time></span><span>'+text('분석 시각','Analyzed')+' <time>'+esc(row.d.analyzed_at?stamp(row.d.analyzed_at):text('확인 중','Pending'))+'</time></span></div>';
      return '<article class="vision-compare-photo">'+(id?figure(id,label+(overlay?' · '+text('오버레이','Overlay'):''),row.day):'<div class="vision-compare-empty">'+label+' · '+(overlay?text('오버레이 없음','No overlay'):text('원본 사진 없음','No original photo'))+'</div>')+times+'</article>';
    };
    return '<section class="vision-daily vision-comparison">'+heading+groups.map(({key,rows,before,after,baselineFound,measurementScope,targetKey},index)=>{
      const delta=before.day!==after.day&&Number.isFinite(before.value)&&Number.isFinite(after.value)?(after.value-before.value)*100:null;
      const roi=measurementScope==='fixed_target_roi';
      const summary='<div class="vision-comparison-summary"><strong>'+(roi?text('선택 영역 설치율','ROI installed'):text('표면 설치율','Surface installed'))+' '+dailyPercent(after.value)+'</strong><span>'+text('전일 대비','Since prior day')+' '+change(after.delta)+(after.delta!==null&&!after.deltaOfficial?' · '+text('참고','Reference'):'')+'</span><span>'+text('비포 대비','Since before')+' '+change(delta)+(delta!==null&&(!before.official||!after.official)?' · '+text('참고','Reference'):'')+'</span><small class="tag '+(after.official?'confirmed':'neutral')+'">'+state(after)+'</small></div>';
      const table='<div class="vision-daily-values"><table><caption>'+text('날짜별 설치율 판정','Daily installed measurements')+'</caption><thead><tr>'+[text('날짜','Date'),text('설치율','Installed'),text('전일 대비','Daily change'),text('판정','Validity')].map(x=>'<th scope="col">'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr><td>'+esc(row.day)+'</td><td>'+dailyPercent(row.value)+'</td><td>'+change(row.delta)+'</td><td>'+state(row)+'</td></tr>').join('')+'</tbody></table></div>';
      const d=after.d,reviewTarget=task.ai_review?.can_review,counts=d.candidate_status_counts||{};
      const processing=d.display_phase==='provisional'?'<p class="detail-note">'+text('후보 ','Candidates ')+Number(d.candidate_count||0)+text('개','')+(counts.processing?' · '+text('처리 중 ','Processing ')+Number(counts.processing):'')+(counts.failed?' · '+text('실패 ','Failed ')+Number(counts.failed):'')+'</p>':'';
      const reject=!roi&&canReviewDaily()&&task.status!=='confirmed'&&!reviewTarget&&d.can_review!==false&&!d.comparison_only&&after.official&&dailyId(d)&&dailyCandidateId(d)&&d.raw_result_sha256&&dailyReviewState(d)!=='rejected'?'<div class="vision-daily-actions"><button class="secondary daily-reject" data-daily-reject="'+esc(dailyId(d))+'">'+text('일일 분석 반려','Reject daily analysis')+'</button></div>':'';
      const baseline='<p class="vision-baseline-note">'+(baselineFound?text('비포 기준 · 설치율 5% 이하인 가장 최근 관측','Before · latest observation at or below 5% installed'):text('5% 이하 비포 없음 · 작업 첫 관측을 표시합니다.','No before at or below 5% · showing the first task observation.'))+(before.beforeTask?' · '+text('착수 전 비교용','Pre-start reference'):'')+'</p>';
      const limited=rows.some(row=>row.d.comparison_limited_context)?'<p class="detail-note">'+text('이전 자료의 구도 연결 정보가 부족해 다른 날짜와 연결하지 않고 표시합니다.','Earlier records lack complete view identity and are shown without linking different dates.')+'</p>':'';
      return '<section class="vision-compare-context">'+(roi?'<h4>'+text('선택 영역','Target ROI')+' · '+esc(targetKey)+'</h4>':groups.length>1?'<h4>'+text('촬영 구도','Camera view')+' '+(index+1)+'</h4>':'')+summary+baseline+limited+processing+'<div class="vision-compare-row">'+imageCard(before,true)+imageCard(after,false)+'</div><div class="vision-compare-row">'+imageCard(before,true,true)+imageCard(after,false,true)+'</div>'+(before.day===after.day?'<p class="detail-note">'+text('비포와 애프터가 같은 관측입니다. 다음 관측부터 변화를 비교합니다.','Before and after use the same observation. Comparison begins with the next observation.')+'</p>':'')+visionTrend(rows,text)+table+'<p class="detail-note">'+(roi?text('승인된 해당 ROI의 설치 비율입니다. 다른 ROI나 표면 전체와 합산하지 않으며 작업 완료는 본사가 확인합니다.','The ratio is for this approved ROI. Different ROIs and whole surfaces are kept separate; HQ confirms task completion.'):text('사진에서 감지된 표면의 설치 비율입니다. 검토용 값은 공식 판정과 구분하며 작업 완료는 본사가 확인합니다.','The ratio measures the detected surface in the photo. Review-only values are unconfirmed; HQ confirms task completion.'))+'</p>'+reject+'</section>';
    }).join('')+'</section>';
  }
  function photoFor(t){return t.latest_submission?.files?.[0]?.id||t.ai_review?.source?.photo_file_id||DailyPhoto?.forTask(t,dailyItems,{start:start(),end:finish()})||material?.tasks?.find(x=>x.task_id===t.id)?.analyses?.[0]?.observations?.at(-1)?.photo_file_id}
  function ganttProgress(){
    const today=new Intl.DateTimeFormat('en-CA',{timeZone:site.timezone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
    const progress=AlohaTaskSummary.currentProgress(all,activeOrigin,site.timezone,today);
    return site.lifecycle_status==='closed'?{...progress,week:null}:progress;
  }
  function baselineWeek(record,rows=[],origin=null){
    const p=record?.progress_summary;
    if(record?.lifecycle_status!=='closed'&&Number.isInteger(p?.current_week)&&p.current_week>0)return p.current_week;
    if(p?.stage==='upcoming')return 1;
    const first=p?.origin||origin,last=p?.finish||rows.map(t=>t.planned_finish).filter(Boolean).sort().at(-1);
    if(!p&&rows.length&&record?.lifecycle_status!=='closed'){
      const today=new Intl.DateTimeFormat('en-CA',{timeZone:record.timezone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
      const current=AlohaTaskSummary.currentProgress(rows,first,record.timezone,today).week;if(current)return current;
    }
    return first&&last?Math.max(1,Math.floor((Date.parse(last)-Date.parse(first))/(7*day))+1):1;
  }
  function normalizeBaselineWeek(record){
    week=baselineWeek(record);hasLinkedWeek=false;
    const url=new URL(mountedURL);url.searchParams.set('week',String(week));history.replaceState(null,'',url);document.dispatchEvent(new Event('aloha:route-state'));
  }
  function restoreGanttWeek(){
    if(!hasLinkedWeek)week=baselineWeek(site,all,activeOrigin);
    const url=new URL(mountedURL);url.searchParams.set('week',String(week));history.replaceState(null,'',url);document.dispatchEvent(new Event('aloha:route-state'));
  }
  function reportWeekCount(){
    const end=all.map(t=>t.planned_finish).filter(Boolean).sort().at(-1);
    const total=end?Math.max(1,Math.floor((Date.parse(end)-Date.parse(activeOrigin))/(7*day))+1):weekCount();
    const progress=ganttProgress(),reference=material?.report_reference_date||(progress.basis==='demo'?progress.date:null);
    const value=Date.parse(reference||'');
    return Number.isFinite(value)?Math.min(total,Math.max(1,Math.floor((value-Date.parse(activeOrigin))/(7*day))+1)):total;
  }
  function weekOptions(){return Array.from({length:page==='report'?reportWeekCount():weekCount()},(_,i)=>'<option value="'+(i+1)+'">제'+(i+1)+'주 · '+short(weekStart(i+1))+'</option>').join('')}
  // Preserve the home layout and handlers when only its displayed values change.
  function patchHomeMarkup(parent,html){
    const template=document.createElement('template');template.innerHTML=html;
    const sync=(target,source)=>{
      for(let i=0;i<source.childNodes.length;i++){
        const next=source.childNodes[i],old=target.childNodes[i];
        if(!old){target.append(next.cloneNode(true));continue;}
        if(old.nodeType!==next.nodeType||old.nodeName!==next.nodeName){old.replaceWith(next.cloneNode(true));continue;}
        if(next.nodeType===3){if(old.nodeValue!==next.nodeValue)old.nodeValue=next.nodeValue;continue;}
        if(next.nodeType!==1)continue;
        for(const a of [...old.attributes])if(!next.hasAttribute(a.name))old.removeAttribute(a.name);
        for(const a of next.attributes)if(old.getAttribute(a.name)!==a.value)old.setAttribute(a.name,a.value);
        sync(old,next);
      }
      while(target.childNodes.length>source.childNodes.length)target.lastChild.remove();
    };
    sync(parent,template.content);
  }
  function homeBusy(value,id=''){
    const card=$('.map-selection');if(card){card.setAttribute('aria-busy',String(value));
      const label=catalogue().find(s=>s.id===id)?.name||'';
      if(value)card.dataset.pendingLabel=label+(window.AlohaI18n?.locale?.().startsWith('en')?' · Loading…':' · 자료 확인 중…');else delete card.dataset.pendingLabel;}
    document.querySelectorAll('[data-live-site]').forEach(el=>{if(value)el.dataset.pending=String(el.dataset.liveSite===id);else delete el.dataset.pending;});
  }
  const siteChatAllowed=record=>record?.site_communication_enabled===true&&['hq','field'].includes(record.role)&&!record.deletion_requested_at;
  function noScheduleChat(record){
    site=record;activeSchedule=null;chosenSite=record.code;all=[];tasks=[];requests=[];
    const title=$('.heading h1');if(title)title.textContent=siteTitle();
    const timeline=$('.work > .timeline');if(timeline){timeline.replaceChildren();const notice=document.createElement('p');notice.textContent='공정표 자료 필요';timeline.append(notice);}
    $('.work > .main')?.remove();$('.work > .demo')?.remove();
    const url=new URL(location.href);url.searchParams.set('view','site-chat');history.replaceState(null,'',url.pathname+url.search+url.hash);document.dispatchEvent(new Event('aloha:route-state'));
    navigation();document.body.removeAttribute('data-loading');document.body.dataset.ready='true';chatReady=true;chatChanged();
  }
  function navigation(){
    const stamp=JSON.stringify([session.role,session.can_approve,sites,catalogue(),week]);
    if(stamp!==lifecycleStamp){lifecycleStamp=stamp;queueMicrotask(()=>window.AlohaSiteLifecycle?.mount({api,session,sites,catalogue:catalogue(),link,refresh:async()=>{api.invalidate();location.assign(link('index.html'));}}));}
    $('.brand').href=link('index.html');
    if(session.role==='field')$('.brand').setAttribute('aria-label','담당 현장으로 이동');
    document.querySelectorAll('.tabs a').forEach(a=>{const file=a.getAttribute('href').split('?')[0];a.href=link(file);if(session.role==='field'&&file==='01-hq-review.html')a.textContent='현장 작업'});
    if($('.tabs'))$('.tabs').setAttribute('aria-label',siteTitle()+' 메뉴');
    document.querySelectorAll('a[data-live-file]').forEach(a=>a.href=link(a.dataset.liveFile));
    const list=$('.site-list'),closed=list.querySelector('[data-mobile-closed-sites]');
    const markup=catalogue().filter(s=>s.lifecycle_status!=='closed').map(s=>'<div class="site-entry"><a class="site '+(chosenSite===s.id?'active':'')+'" data-live-site="'+esc(s.id)+'" href="'+link('00-site-overview.html',null,s.id)+'"><span class="site-name">'+esc(s.name)+'<small>'+esc(s.connected?'':'자료 준비 중')+'</small></span>'+(s.actionsKnown?(s.count>0?'<span class="badge" aria-label="대기 작업 '+s.count+'개">'+s.count+'</span>':''):'<span class="site-check" aria-label="대기 작업 확인 중">—</span>')+'</a></div>').join('');
    patchHomeMarkup(list,markup+(closed?closed.outerHTML:''));
    if($('#home-menu')){$('#home-menu').href=link('index.html');$('#home-menu').classList.toggle('active',page==='home');}
    const review=$('.tabs a[href^="01-hq"] .badge');if(review){const count=AlohaTaskSummary.summarize(all,requests).pending;review.textContent=count;review.classList.toggle('review-tab-count',count>0)}
    document.querySelectorAll('.footer,.home-footer,.demo').forEach(el=>{if(!el.closest('.demo-dialog'))el.innerHTML='<span>'+esc(site.timezone)+'</span><span>ALO YOGA / STORE PROJECTS</span>'});
  }
  async function load(){
    resetPhotos();
    storeViews.clear();const g=++generation;if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}detailGeneration++;storeGeneration++;material=null;storeScope={ready:false,connected:true,name:catalogue().find(s=>s.id===chosenSite)?.name};chatReady=false;chatChanged();preload.cancel();state('');
    document.body.setAttribute('data-fetching','');$('.brea-management')?.setAttribute('aria-busy','false');
    const picker=$('#report-week')||$('#native-week');if(picker)picker.disabled=true;
    try{
      if(page==='home'&&!activeSchedule){const next=chosenSite?await readStore(chosenSite,week):{ready:true,connected:false};if(g!==generation)return;storeScope=next;navigation();renderHome();document.body.removeAttribute('data-loading');document.body.dataset.ready='true';return;}
      const allTaskRequest=api.tasks(site.code,activeSchedule);
      if(page==='report'){
        all=(await allTaskRequest).items;if(g!==generation)return;
        const bounded=Math.min(Math.max(1,week),reportWeekCount());
        if(hasLinkedWeek&&week===requestedWeek&&week!==bounded)throw Error('링크에 지정된 주차의 보고서를 이 화면에서 열 수 없습니다.');
        if(week!==bounded){week=bounded;const url=new URL(mountedURL);url.searchParams.set('week',String(week));history.replaceState(null,'',url);document.dispatchEvent(new Event('aloha:route-state'));}
      }
      const dailyRequest=['home','gantt','review'].includes(page)?api.dailyRecords(site.code,{schedule_id:activeSchedule,date_from:start(),date_to:finish(),limit:31}).then(x=>({items:x.items||[]})).catch(e=>({items:[],error:e.message})):Promise.resolve({items:[]});
      const result=await Promise.all([api.tasks(site.code,activeSchedule,start()),allTaskRequest,page==='report'?api.reportInput(site.code,activeSchedule,start(),'latest_approved'):Promise.resolve(null),site.role==='viewer'?Promise.resolve({items:[]}):api.changeRequests(site.code,activeSchedule),page==='report'?allReports(site.code,activeSchedule):Promise.resolve({items:[]}),dailyRequest,api.sites()]);
      if(g!==generation)return;
      loadedWeek=week;[tasks,all,material,requests,reports]=[result[0].items,result[1].items,result[2],result[3].items,result[4].items];sites=result[6];dailyItems=result[5].items;dailyError=result[5].error?'AI 일일 조회를 사용할 수 없습니다. 서버 배포 상태를 확인해 주세요.':'';
      if(page==='review'&&reviewRange==='current'){const current=reviewPeriod();if(current.week>=1&&current.week<=weekCount()&&week!==current.week){week=current.week;syncReviewURL();return load()}}
      const select=$('#report-week')||$('#native-week');if(select){select.innerHTML=weekOptions();select.value=week;}
      navigation();
      if(page==='home'){await refreshStore();if(g!==generation)return;renderHome()}else if(page==='gantt')renderGantt();else if(page==='review')renderReview();else renderReport();
      document.body.removeAttribute('data-loading');document.body.dataset.ready='true';chatReady=true;chatChanged();state('');if(page==='gantt'){noticeCleanup?.();noticeCleanup=actions?.notice?.($('.heading'));}
      if(page==='home')setTimeout(()=>{if(g!==generation||page!=='home'||pendingStore)return;for(const id of ['costa-mesa','las-vegas'].filter(id=>id!==chosenSite&&sites.some(s=>s.code===id)))readStore(id,week).catch(()=>{})},500);
    }catch(e){if(g===generation){document.body.removeAttribute('data-loading');error(e);document.body.setAttribute('data-load-error','true')}}
    finally{if(g===generation){document.body.removeAttribute('data-fetching');if(picker)picker.disabled=creating||page==='home'}}
  }
  async function refreshOverview(){
    if(window.AlohaPunchIntegration?.isOpen?.())return;
    const blocked=()=>document.hidden||overviewStopped||pendingStore||!chatReady||document.body.hasAttribute('data-fetching')||document.querySelector('.demo-dialog,dialog[open],[role="dialog"]')||document.activeElement?.matches('input,textarea,[contenteditable="true"]');
    if(!['home','gantt'].includes(page)||overviewRefreshing||blocked())return;
    const c=page==='home'&&chosenSite!=='brea'?storeScope:null;
    const record=c?c.site:site,code=record?.code,schedule=c?c.schedule:activeSchedule;
    const scoped=!!(code&&schedule&&(!c||c.ready&&c.connected&&!c.sourceOnly));
    if(!scoped&&page!=='home')return;
    overviewRefreshing=true;
    const g=generation,sg=storeGeneration,id=chosenSite,number=week,wide=full;
    const current=()=>g===generation&&sg===storeGeneration&&id===chosenSite&&number===week&&wide===full&&!blocked();
    const from=c?c.start:start(),to=c?c.end:finish(),previousAll=c?(c.all||[]):all,previousDaily=c?(c.dailyItems||[]):dailyItems,previousError=(c?c.dailyError:dailyError)||'';
    try{
      api.invalidate();
      const [taskResult,dailyResult,siteResult]=await Promise.allSettled([scoped?api.tasks(code,schedule):Promise.resolve({items:previousAll}),scoped?api.dailyRecords(code,{schedule_id:schedule,date_from:from,date_to:to,limit:31}).then(x=>({items:x.items||[],error:''})).catch(e=>({items:previousDaily,error:e.message})):Promise.resolve({items:previousDaily,error:previousError}),api.sites()]);
      if(!current())return;
      if(siteResult.status==='rejected')throw siteResult.reason;
      const updatedSites=siteResult.value,updatedSite=updatedSites.find(s=>s.code===(code||id));
      if((id&&(!updatedSite||updatedSite.deletion_requested_at||page==='home'&&updatedSite.lifecycle_status==='closed'))||(!id&&updatedSites.some(s=>!s.deletion_requested_at&&s.lifecycle_status!=='closed'))){sites=updatedSites;location.replace(link('index.html'));return;}
      if(taskResult.status==='rejected')throw taskResult.reason;
      if(dailyResult.status==='rejected')throw dailyResult.reason;
      const next=taskResult.value,daily=dailyResult.value,previousSite=sites.find(s=>s.code===code);
      const projectChanged=scoped&&(JSON.stringify([next.items,daily.items,daily.error,updatedSite?.pending_actions])!==JSON.stringify([previousAll,previousDaily,previousError,previousSite?.pending_actions]));
      const sitesChanged=JSON.stringify(updatedSites)!==JSON.stringify(sites);
      if(!projectChanged&&!sitesChanged){if(page==='gantt'&&selected&&$('.main > .panel')?.dataset.loaded==='error')await detail(selected,$('.main > .panel'),true);return;}
      let weekly,changes;
      if(projectChanged){[weekly,changes]=await Promise.all([api.tasks(code,schedule,from),['field','hq'].includes(record.role)?api.changeRequests(code,schedule):Promise.resolve({items:[]})]);if(!current())return;}
      const selection=selected,position={x:window.scrollX,y:window.scrollY,panels:[...document.querySelectorAll('.work,.main,.panel,.gantt-scroll,#chart')].map(el=>({el,top:el.scrollTop,left:el.scrollLeft}))};
      sites=updatedSites;
      if(page==='home'){const currentSite=catalogue().find(s=>s.id===id);if((id&&(!currentSite||currentSite.lifecycle_status==='closed'))||(!id&&catalogue().some(s=>s.lifecycle_status!=='closed'))){location.replace(link('index.html'));return;}}
      if(projectChanged){
        preload.cancel();
        if(c){
          storeScope={...c,site:updatedSite||record,all:next.items,tasks:weekly.items,requests:changes.items,dailyItems:daily.items,dailyError:daily.error};
          for(const key of storeViews.keys())if(key.startsWith(id+':'))storeViews.delete(key);
          storeViews.set(id+':'+number,{promise:Promise.resolve(storeScope),expires:Date.now()+15000,epoch:api._cacheGeneration,settled:true});
        }else{all=next.items;tasks=weekly.items;requests=changes.items;dailyItems=daily.items;dailyError=daily.error;site=updatedSite||record;material=null;loadedWeek=number;}
      }
      navigation();
      if(page==='home'){
        if(projectChanged||!scoped)renderHome();
        else{renderMapTotals();renderMapSummary();AWSMap.draw(catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed'),chosenSite,selectSite);}
      }else if(projectChanged)await renderGantt();
      if(!current()||selection!==selected)return;
      for(const p of position.panels)if(p.el.isConnected){p.el.scrollTop=p.top;p.el.scrollLeft=p.left;}window.scrollTo(position.x,position.y);chatChanged();state('');
    }catch(e){if(current())state(e.status===401?'로그인 세션을 확인하세요.':'자동 갱신을 잠시 사용할 수 없습니다. 다음 확인 때 다시 시도합니다.',true)}
    finally{overviewRefreshing=false}
  }
  async function refreshReview(){
    if(window.AlohaPunchIntegration?.isOpen?.())return;
    const blocked=()=>document.hidden||reviewRefreshStopped||!chatReady||document.body.hasAttribute('data-fetching')||document.querySelector('.demo-dialog,dialog[open],[role="dialog"]')||document.activeElement?.matches('input,textarea,[contenteditable="true"]');
    if(page!=='review'||reviewRefreshing||blocked())return;
    reviewRefreshing=true;
    const g=generation,code=site.code,schedule=activeSchedule,period=week,range=reviewRange;let mode=scope;
    const current=()=>g===generation&&code===site.code&&schedule===activeSchedule&&period===week&&range===reviewRange&&mode===scope&&!blocked();
    try{
      api.invalidate();
      const next=await api.tasks(code,schedule);
      if(!current())return;
      if(JSON.stringify(next.items)===JSON.stringify(all)){if(selected&&$('#detail')?.dataset.loaded==='error'){await detail(selected,$('#detail'));if(current()&&$('#detail').dataset.loaded==='true')state('')}return;}
      const [weekly,changes,daily,updatedSites]=await Promise.all([api.tasks(code,schedule,start()),site.role==='viewer'?Promise.resolve({items:[]}):api.changeRequests(code,schedule),api.dailyRecords(code,{schedule_id:schedule,date_from:start(),date_to:finish(),limit:31}),api.sites()]);
      if(!current())return;
      const previous=all.find(t=>t.id===selected),updated=next.items.find(t=>t.id===selected);
      const oldGroup=previous&&AWSView.group(previous,requests),newGroup=updated&&AWSView.group(updated,changes.items);
      const selection=selected,position={list:$('#task-list')?.scrollTop||0,detail:$('#detail')?.scrollTop||0,x:window.scrollX,y:window.scrollY};
      preload.cancel();all=next.items;tasks=weekly.items;requests=changes.items;dailyItems=daily.items||[];dailyError='';sites=updatedSites;material=null;
      if(oldGroup&&newGroup&&oldGroup!==newGroup&&filter===oldGroup){filter=newGroup;syncReviewURL();mode=scope}
      navigation();await renderReview(true);
      if(!current()||selection!==selected)return;
      if($('#task-list'))$('#task-list').scrollTop=position.list;if($('#detail'))$('#detail').scrollTop=position.detail;window.scrollTo(position.x,position.y);chatChanged();state('');
    }catch(e){if(current())state(e.status===401?'로그인 세션을 확인하세요.':'자동 갱신을 잠시 사용할 수 없습니다. 다음 확인 때 다시 시도합니다.',true)}
    finally{reviewRefreshing=false}
  }
  function changeWeek(value){
    if(page==='home')return;
    week=Number(value);selected=null;full=false;
    if(page==='review'){reviewRange='custom';syncReviewURL()}else{scope='week';filter='all';history.replaceState(null,'','?mode='+(page==='report'?'api':'aws')+'&week='+week+'&site='+encodeURIComponent(chosenSite));document.dispatchEvent(new Event('aloha:route-state'))}
    if(page==='home'&&chosenSite!=='brea')return selectSite(chosenSite,{force:true});return load()
  }
  function addStore(e){e?.preventDefault();if(!api)return;if(page!=='home'){location.href=link('index.html')+'&add=1';return}AWSSiteCreate({api,onCreated:async created=>{sites=await api.sites();await selectSite(created.code,{force:true});}})}
  function scheduleButton(){const record=AWSStoreChat.match(chosenSite,sites,aliasDefault());let button=$('.home-schedule-button');if(record?.role!=='hq'){if(button)button.hidden=true;return;}if(!button){button=document.createElement('button');button.className='secondary home-schedule-button';button.textContent='공정표 등록·이력';($('.home-site-info')||$('.brea-management')).append(button)}button.hidden=false;button.onclick=()=>AWSScheduleIntake({api,site:record,onComplete:async()=>{api.invalidate();await selectSite(chosenSite,{force:true})}});}
  async function startPage(connection=null,snapshot=null){
    try{({api,session}=connection||await AWSConnection.open(null))}catch(e){document.body.removeAttribute('data-loading');document.body.setAttribute('data-load-error','true');error(e);return}
    if(session.role==='field'&&['home','review'].includes(page)){const requestedWeek=Number(params.get('week'));week=Number.isInteger(requestedWeek)&&requestedWeek>=1&&requestedWeek<=52?requestedWeek:6;location.replace('/fe/'+link('02-field-submission.html',null,session.site_code));return}
    // The final FE's SVG brand and sidebar are retained without substituting text.
    $('.powered').textContent='POWERED BY ALOHA';
    if(session.role!=='field'&&!$('#home-menu')){const home=document.createElement('a');home.className='sidebar-home '+(page==='home'?'active':'');home.id='home-menu';home.href=link('index.html');home.innerHTML='<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M2 9.2 10 2l8 7.2M4.5 7.8V18h11V7.8M8 18v-6h4v6"/></svg><span>홈</span>';$('.site-group').prepend(home);}
    document.querySelectorAll('#report.modal,#reject-modal').forEach(e=>e.remove());
    document.querySelectorAll('.site-add,#add-site').forEach(e=>{if(session.role==='field'){e.remove();return}e.onclick=addStore;e.setAttribute('aria-disabled','true')});
    $('.side-footer strong').textContent=session.role==='field'?'현장관리자':'중앙관리자';
    $('.heading h1').textContent=titles[page];document.title='alo · '+titles[page];
    const status=document.createElement('p');status.id='live-state';status.className='live-state';status.setAttribute('role','status');$('.heading').after(status);
    if(page==='gantt')document.body.classList.add('gantt-screen');
    if(page==='review')document.body.classList.add('review-screen');
    if(page==='review'){
      $('.heading h1').textContent='브레아 매장';
      $('.head-actions').innerHTML='';
      const routes=document.createElement('section');routes.className='review-routes';routes.setAttribute('aria-label','작업 처리 상태');$('.summary').replaceWith(routes);
    }else if(page==='gantt'){
      $('.head-actions').innerHTML='<button class="secondary" id="classify-tasks">작업 분류</button>';
    }else if(page==='home'){
      document.body.classList.add('home-screen');
      $('.head-actions').insertAdjacentHTML('afterbegin','<label class="home-week">조회 주차 <select id="native-week" aria-label="조회 주차">'+weekOptions()+'</select></label>');
    }
    if($('#native-week')){$('#native-week').value=week;$('#native-week').onchange=e=>changeWeek(e.target.value);}
    try{
      photos ||= ProjectPhotoLoader.create({api});photos.reset(photoScope);sites=snapshot?snapshot.sites:await api.sites();
      let linkedSite=requestedSite?(page==='home'?AWSStoreChat.match(requestedSite,sites,aliasDefault()):sites.find(s=>s.code===requestedSite)):null;
      if(linkedSite?.deletion_requested_at)linkedSite=null;
      if(requestedSite&&!linkedSite&&page!=='home')throw Error('링크에 지정된 매장을 조회할 수 없습니다. 매장 주소와 접근 권한을 확인해 주세요.');
      if(page==='home'&&!activeSite(linkedSite)){
        chosenSite=homeSite(requestedSite);linkedSite=AWSStoreChat.match(chosenSite,sites,aliasDefault())||null;
        const url=new URL(mountedURL);if(chosenSite)url.searchParams.set('site',chosenSite);else url.searchParams.delete('site');
        history.replaceState(null,'',url.pathname+url.search+url.hash);document.dispatchEvent(new Event('aloha:route-state'));
      }
      site=linkedSite||sites.find(s=>s.code===session.site_code&&!s.deletion_requested_at)||sites.find(s=>!s.deletion_requested_at)||sites[0]||(page==='home'?{code:'',name:'',timezone:'',role:session.role}:null);
      if(!site)throw Error('접근 가능한 매장이 없습니다.');
      if(page==='home'||page==='gantt'){const expected=baselineWeek(site);if(snapshot&&week!==expected)snapshot=null;normalizeBaselineWeek(site);}
      if(page!=='home'&&!linkedSite&&!catalogue().some(s=>s.id===chosenSite)){location.replace(link('index.html',null,sites.find(s=>!s.deletion_requested_at&&s.lifecycle_status!=='closed')?.code||''));return;}
      const canCreate=session.role==='hq'&&sites.some(s=>s.role==='hq');document.querySelectorAll('.site-add,#add-site').forEach(e=>{e.hidden=!canCreate;e.removeAttribute('aria-disabled')});
      if(!$('.account-links'))$('.side-footer').insertAdjacentHTML('beforeend','<div class="account-links"><a href="/login">계정 · 로그아웃</a>'+(session.can_approve?'<a href="/account-requests">계정 관리</a>':'')+'</div>');
      if(page==='home'&&!sites.some(activeSite)){chosenSite='';activeSchedule=null;navigation();renderHome();document.body.removeAttribute('data-loading');document.body.dataset.ready='true';return;}
      if(page==='home'&&!linkedSite){const visible=catalogue().filter(s=>s.lifecycle_status!=='closed');if(!visible.some(s=>s.id===chosenSite))chosenSite=visible[0]?.id||'';}activeSchedule=snapshot?snapshot.activeSchedule:session.schedule_id;if(!sites.some(s=>!s.deletion_requested_at)){navigation();renderHome();document.body.removeAttribute('data-loading');document.body.dataset.ready='true';return;}if(!snapshot&&site.code!==session.site_code)activeSchedule=(await api.schedules(site.code))[0]?.id;
      if(!snapshot&&page!=='home'&&(linkedSite||chosenSite!=='brea')){
        const chosen=catalogue().find(s=>s.id===chosenSite);
        const connected=await AWSStoreChat.resolve({id:chosenSite,name:linkedSite?.name||chosen?.name,sites,defaultCode:linkedSite?.code||session.site_code,api,week});
        if(!connected.connected||!connected.schedule){if(page==='gantt'&&siteChatAllowed(connected.site)){noScheduleChat(connected.site);return}throw Error(connected.reason||'이 매장의 공정표를 확인할 수 없습니다.');}
        site=connected.site;activeSchedule=connected.schedule;activeOrigin=connected.origin;
      }
      if(page==='gantt'&&!activeSchedule&&siteChatAllowed(site)){noScheduleChat(site);return}
      if(page==='review'&&site.lifecycle_status==='closed'&&!explicitScope)scope='completed';
      actions=AWSActions({api,session:{...session,schedule_id:activeSchedule},site,refresh:load,onError:error,getTasks:()=>all,week:()=>week});
      if($('#classify-tasks')){if(site.role!=='hq')$('#classify-tasks').style.display='none';else $('#classify-tasks').onclick=()=>actions.classifyList();}
      if($('#native-requests')){if(site.role==='viewer')$('#native-requests').style.display='none';else $('#native-requests').onclick=actions.requestList;}
      if(page==='report')setupReport();
      if(page==='gantt'){$('#full-view').onclick=()=>{full=true;renderGantt()};$('#week-view').onclick=()=>{full=false;renderGantt()}}
      if(snapshot){
        Object.assign(document.body.dataset,{ready:'true'});document.body.removeAttribute('data-loading');
        navigation();if(page==='home')renderHome();else if(page==='gantt')await renderGantt();else if(page==='review')await renderReview(true);else renderReport();
        chatReady=true;chatChanged();if(page==='gantt')noticeCleanup=actions?.notice?.($('.heading'));
      }else{
        if(page==='gantt'){all=(await api.tasks(site.code,activeSchedule)).items;restoreGanttWeek()}
        await load();
      }
      if(page==='review')reviewRefreshTimer=setInterval(refreshReview,10000);
      if(['home','gantt'].includes(page))overviewTimer=setInterval(refreshOverview,10000);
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
    const record=AWSStoreChat.match(chosenSite,sites,aliasDefault()),last=record?.lifecycle_status==='closed'||['overdue','completed'].includes(record?.progress_summary?.stage);
    const label=count.parentElement?.firstChild;if(label?.nodeType===3)label.nodeValue=reportText(last?'마지막 주차 작업':'이번 주 작업',last?'Last week tasks':'This week tasks');
    const weekLabel=$('#selected-week')?.parentElement?.firstChild;if(weekLabel?.nodeType===3)weekLabel.nodeValue=reportText(last?'마지막 주차':'이번 주',last?'Last week':'This week');
  }
  function siteProgressRows(entries){
    const currentWeek=s=>Number.isInteger(s.progressSummary?.current_week)&&s.progressSummary.current_week>0?s.progressSummary.current_week:Infinity;
    const ordered=[...entries].sort((a,b)=>currentWeek(a)-currentWeek(b)||a.name.localeCompare(b.name,window.AlohaI18n?.locale?.()));
    const stages={no_schedule:reportText('공정표 없음','No schedule'),empty_schedule:reportText('작업 없음','No tasks'),completed:reportText('완료','Complete'),upcoming:reportText('시작 전','Upcoming'),overdue:reportText('일정 경과','Overdue'),unknown:reportText('확인 필요','Unknown')};
    const heading='<div class="site-progress-key" aria-hidden="true"><span>'+reportText('매장','Store')+'</span><span>'+reportText('완료/전체','Done/Total')+'</span><span>'+reportText('주차','Week')+'</span></div>';
    return heading+'<div class="home-stat-rows">'+ordered.map(s=>{
      const p=s.progressSummary,w=currentWeek(s),known=p&&Number.isInteger(p.total_tasks)&&Number.isInteger(p.confirmed_tasks);
      const ratio=known&&p.stage!=='no_schedule'?p.confirmed_tasks+'/'+p.total_tasks:'—',stage=w!==Infinity?'W'+w:stages[p?.stage]||reportText('확인 필요','Unknown');
      return '<div class="site-progress-row" data-progress-site="'+esc(s.id)+'" data-progress-week="'+(w===Infinity?'':w)+'"><span>'+esc(s.name)+'</span><span>'+esc(ratio)+'</span><span>'+esc(stage)+'</span></div>';
    }).join('')+'</div>';
  }
  function renderMapTotals(){
    if(page!=='home')return;
    const entries=catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed'),known=entries.filter(s=>s.actionsKnown);
    const cards=document.querySelectorAll('.home-stat');if(cards.length<3)return;
    const stamp=JSON.stringify([entries.map(s=>[s.id,s.name,s.actionsKnown,s.count,s.pendingBreakdown,s.progressSummary]),window.AlohaI18n?.locale?.()]);
    const host=cards[0].parentElement;if(host.dataset.homeTotals===stamp)return;host.dataset.homeTotals=stamp;
    const positions=Array.from(cards,c=>{const list=c.querySelector('.home-stat-details');return {top:list?.scrollTop||0,focused:!!list?.contains(document.activeElement)}});
    cards.forEach(c=>c.querySelector('.home-stat-details')?.remove());
    const totals=[entries.length,known.length?known.reduce((n,s)=>n+s.count,0):'—',known.length?known.reduce((n,s)=>n+(s.pendingBreakdown?.change_request||0),0):'—'];
    const names=['진행 중인 매장','검토할 작업(전체매장)','변경 요청 작업'];
    cards.forEach((c,i)=>{c.querySelector('strong').textContent=totals[i];c.querySelector('span').textContent=names[i]});
    for(const [index,items] of [[0,entries],[1,known.filter(s=>s.count).map(s=>[s.name,s.count])],[2,known.filter(s=>s.pendingBreakdown?.change_request).map(s=>[s.name,s.pendingBreakdown.change_request])]]){
      if(!items.length)continue;
      const detail=document.createElement('div');detail.className='home-stat-details';detail.setAttribute('role','region');detail.setAttribute('aria-label',names[index]);detail.tabIndex=0;
      detail.innerHTML=index===0?siteProgressRows(items):'<div class="pending-breakdown home-stat-rows">'+items.map(([name,count])=>'<span class="pending-breakdown-row"><span>'+esc(name)+'</span><span>'+count+'개 작업</span></span>').join('')+'</div>';
      cards[index].append(detail);detail.scrollTop=positions[index].top;if(positions[index].focused)detail.focus({preventScroll:true});
    }
  }
  function renderMapSummary(){
    const chosen=catalogue().find(s=>s.id===chosenSite),record=AWSStoreChat.match(chosenSite,sites,aliasDefault());
    if(!chosen)return;
    $('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone||'';
    $('#selected-status').textContent='';$('#selected-status').hidden=true;
    const counts=record?.pending_actions,hint=$('#selected-hint');
    const pendingTasks=counts?.task_count??counts?.total??0;
    const previous=hint.querySelector('.selected-pending-details');
    const expanded=previous?.open&&previous.dataset.site===chosenSite;
    const disclosure='<details class="selected-pending-details" data-site="'+esc(chosenSite)+'"'+(expanded?' open':'')+'><summary><span>세부 내역</span><span class="pending-disclosure-closed">펼치기 ▾</span><span class="pending-disclosure-open">닫기 ▴</span></summary>'+pendingRows(counts?.breakdown)+'</details>';
    patchHomeMarkup(hint,pendingTasks?'<a href="'+link('01-hq-review.html')+'&scope=pending">확인 필요 '+pendingTasks+'개 작업 →</a>'+disclosure:'');
    renderMapTotals();
    if(!hint.innerHTML)hint.textContent=counts?'대기 중인 요청이 없습니다.':'';
    const button=hint.querySelector('[data-current-changes]');
    if(button)button.onclick=()=>{
      if(chosenSite==='brea')actions.requestList();
      else if(storeScope.schedule)AWSActions({api,session:{...session,schedule_id:storeScope.schedule},site:storeScope.site,refresh:async()=>{sites=await api.sites();await selectSite(chosenSite,{force:true});},onError:error,getTasks:()=>storeScope.all,week:()=>week}).requestList();
    };
  }
  function latestFieldReport(rows,from,to,timeZone){
    const day=value=>{try{return new Intl.DateTimeFormat('en-CA',{timeZone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(value))}catch{return ''}};
    return rows.filter(t=>{const s=t.latest_submission,d=day(s?.details?.captured_at);return s&&d>=from&&d<=to&&Number.isFinite(s.details.progress_percent)&&(s.files||[]).some(f=>f.id&&f.kind==='photo')}).sort((a,b)=>String(b.latest_submission.occurred_at||'').localeCompare(String(a.latest_submission.occurred_at||'')))[0];
  }
  function renderHome(){
    const entries=catalogue().filter(s=>s.connected&&s.lifecycle_status!=='closed');if(!entries.length){AWSMap.draw([],null,selectSite);document.querySelectorAll('.home-stat strong').forEach(e=>e.textContent='0');$('#selected-name').textContent='진행 중인 매장이 없습니다.';$('#selected-city').textContent='';$('#selected-hint').textContent='종료 매장 메뉴에서 자료를 조회하거나 복구를 신청하세요.';$('#selected-week').textContent='—';$('#selected-gantt').textContent='—';const photo=$('.selected-photo');photo.removeAttribute('src');photo.hidden=true;$('.selected-empty')?.remove();$('.selected-photo-label')?.remove();$('#open-site').removeAttribute('href');$('#open-site').setAttribute('aria-disabled','true');$('.brea-management').textContent='종료 매장 관리에서 복구 신청을 확인할 수 있습니다.';return;}if(!entries.some(s=>s.id===chosenSite))chosenSite=entries[0]?.id||'brea';
    const homePhoto=$('.selected-photo');if(!homePhoto.parentElement.classList.contains('home-photo-frame')){const frame=document.createElement('div');frame.className='home-photo-frame';homePhoto.before(frame);frame.append(homePhoto)}
    homeRendered={id:chosenSite,week,ready:chosenSite==='brea'&&activeSchedule?true:!!storeScope.ready&&!!storeScope.connected};
    syncHomeWeek();
    if((chosenSite!=='brea'||!activeSchedule)&&(!storeScope.ready||!storeScope.connected||storeScope.sourceOnly)){renderOtherStore(entries);scheduleButton();return}
    const c=storeScope,homeAll=chosenSite==='brea'?all:c.all,homeTasks=chosenSite==='brea'?tasks:c.tasks,homeRequests=chosenSite==='brea'?requests:c.requests,homeDaily=chosenSite==='brea'?dailyItems:c.dailyItems,homeStart=chosenSite==='brea'?start():c.start,homeEnd=chosenSite==='brea'?finish():c.end,homeSite=chosenSite==='brea'?site:c.site;
    const canReadRequests=chosenSite==='brea'||c.canReadRequests;
    const homeActions=chosenSite==='brea'?actions:AWSActions({api,session:{...session,schedule_id:c.schedule},site:c.site,refresh:()=>{storeViews.clear();return selectSite(chosenSite,{force:true})},onError:error,getTasks:()=>c.all,week:()=>week});
    const chosen=entries.find(s=>s.id===chosenSite),connected=chosen.connected;
$('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone;
    $('#selected-status').textContent='';$('#selected-status').hidden=true;$('#selected-week').textContent=connected?'제'+week+'주':'미연결';$('#selected-gantt').textContent=connected?homeAll.length+'개 작업':'미연결';
    selectedTaskCounts(homeAll,homeTasks,connected);
    if(connected&&AWSStoreChat.match(chosenSite,sites,aliasDefault())?.pending_actions)renderMapSummary();
    else{patchHomeMarkup($('#selected-hint'),connected?homeHint(homeAll,homeTasks,homeRequests):'현장 자료가 준비되지 않았습니다.');renderMapTotals();}
    const open=$('#open-site');open.onclick=null;open.textContent=connected?'매장 열기 →':'세부 자료 없음';open.setAttribute('aria-disabled',String(!connected));if(connected)open.href=link('00-site-overview.html');else open.removeAttribute('href');
    const latest=connected?DailyPhoto?.latest(homeDaily,{start:homeStart,end:homeEnd}):null;
    const photo=$('.selected-photo');photo.removeAttribute('src');photo.alt=latest?.provisional?'AI 추천 대표 사진 · 임시':'선택한 주차의 현장 사진';photo.hidden=true;
    $('.selected-empty')?.remove();$('.selected-photo-label')?.remove();if(latest){photo.insertAdjacentHTML('afterend','<div class="selected-photo-label">'+esc(DailyPhoto.homeLabel(latest))+'</div>');image(latest.photoId,photo,homeSite.code);}else photo.insertAdjacentHTML('afterend','<div class="selected-empty">'+(connected?'선택한 주차의 현장 사진이 없습니다.':'현장 자료 미연결')+'</div>');
    AWSMap.draw(entries,chosenSite,selectSite);$('.map-note').textContent='매장 위치 · Natural Earth';$('.map-legend span:last-child').textContent='매장을 선택하면 연결 상태와 현지 시간을 확인합니다.';
    const metrics=[['전체 간트 작업',homeAll.length],[reportText(homeSite.lifecycle_status==='closed'||['overdue','completed'].includes(homeSite.progress_summary?.stage)?'마지막 주차':'이번 주',homeSite.lifecycle_status==='closed'||['overdue','completed'].includes(homeSite.progress_summary?.stage)?'Last week':'This week'),'제'+week+'주'],['완료 확인',homeAll.filter(t=>t.status==='confirmed').length],['이번 주 작업',homeTasks.length],['확인 필요',homeAll.filter(t=>AlohaTaskSummary.pending(t,homeRequests)).length],['추가 기간 요청',(canReadRequests?homeRequests.filter(r=>r.status==='pending').length:'—')]];
    const panel=$('.brea-management');panel.classList.add('store-summary');let panelMarkup='<div class="summary-heading"><div><h2>'+esc(chosen.name)+' 전체 관리</h2><span>'+esc(connected?'제'+week+'주 · '+short(homeStart)+' – '+short(homeEnd):'자료 미연결')+'</span></div>'+(connected?'<a class="secondary" href="'+link('00-site-overview.html')+'">매장 관리 열기 →</a>':'')+'</div><div class="summary-metrics">'+metrics.map(([label,value])=>'<div class="summary-metric"><span>'+label+'</span><strong>'+esc(connected?value:'—')+'</strong></div>').join('')+'</div><div class="summary-detail-grid"><section><h3>본사 검토</h3>'+(connected?(homeAll.filter(t=>AlohaTaskSummary.pending(t,homeRequests)).map(t=>'<p><a href="'+link('01-hq-review.html',t.id)+'&scope=pending">'+esc(t.task_name)+' →</a></p>').join('')||'<p>대기 중인 검토가 없습니다.</p>'):'<p>매장 자료 연결 후 확인할 수 있습니다.</p>')+'</section><section><h3>추가 기간 요청</h3>'+(connected?(canReadRequests?homeRequests.filter(r=>r.status==='pending').map(r=>'<p><button class="secondary" data-home-request="'+r.id+'">'+esc(homeAll.find(t=>t.id===r.task_id)?.task_name||'변경 요청')+'</button></p>').join('')||'<p>대기 중인 요청이 없습니다.</p>':'<p>조회할 수 있는 요청이 없습니다.</p>'):'<p>매장 자료 연결 후 확인할 수 있습니다.</p>')+'</section></div>';
    const recent=latestFieldReport(homeAll,homeStart,homeEnd,homeSite.timezone);
    if(recent){const sub=recent.latest_submission,file=sub.files.find(f=>f.kind==='photo');panelMarkup+='<section class="summary-field-report" data-home-field-report="'+esc(recent.id)+'"><h3>최근 현장 보고</h3><strong data-no-translate>'+esc(recent.task_name)+'</strong><p>현장 담당자 보고 · 진행률 '+esc(sub.details.progress_percent)+'% · '+esc(AWSView.status(recent,homeRequests))+'</p>'+figure(file.id,'현장 담당자 제출 사진',stamp(sub.details.captured_at,homeSite.timezone))+'<a class="secondary" href="'+link('01-hq-review.html',recent.id)+'&scope=pending">사진·보고 내용 확인 →</a></section>';}
    patchHomeMarkup(panel,panelMarkup);if(recent)images(panel,homeSite.code);
    panel.querySelectorAll('[data-home-request]').forEach(b=>b.onclick=()=>homeActions.thread(b.dataset.homeRequest));
    if(connected)warmHomePhotos();
    scheduleButton();
  }
  function syncHomeWeek(){
    const picker=$('#native-week'),group=picker?.closest('.home-week');if(group){group.hidden=true;group.style.display='none';}if(picker)picker.disabled=true;
  }
  function readStore(id,number,{force=false,isCurrent=()=>true}={}){
    const key=id+':'+number,old=storeViews.get(key),epoch=api._cacheGeneration;
    if(!force&&old&&old.settled&&old.epoch===epoch&&old.expires>Date.now())return old.promise;
    const chosen=catalogue().find(s=>s.id===id);
    const entry={epoch,settled:false,expires:Date.now()+15000};
    const promise=AWSStoreChat.resolve({id,name:chosen?.name,sites,defaultCode:aliasDefault(),api,week:number,isCurrent}).then(value=>{
      if(!isCurrent())throw new DOMException('Site selection changed','AbortError');
      if(storeViews.get(key)===entry&&api._cacheGeneration===epoch){entry.settled=true;entry.expires=Date.now()+15000;}return value;
    }).catch(error=>{if(storeViews.get(key)===entry)storeViews.delete(key);throw error});
    entry.promise=promise;if(storeViews.size>=12)storeViews.delete(storeViews.keys().next().value);storeViews.set(key,entry);return promise;
  }
  async function refreshStore(){
    const token=++storeGeneration,id=chosenSite,number=week;
    if(id==='brea')return;
    try{const value=await readStore(id,number);if(token===storeGeneration&&id===chosenSite&&number===week)storeScope=value}
    catch(e){if(token===storeGeneration)storeScope={ready:true,connected:false,name:catalogue().find(s=>s.id===id)?.name,reason:'매장 자료 조회에 실패했습니다. '+e.message}}
    chatChanged();
  }
  async function selectSite(id,{force=false}={}){
    week=baselineWeek(AWSStoreChat.match(id,sites,aliasDefault()));
    const number=week;
    if(!force&&homeRendered?.ready&&homeRendered.id===id&&homeRendered.week===number){
      if(pendingStore){storeGeneration++;pendingStore=null;homeBusy(false);}return;
    }
    if(!force&&pendingStore?.id===id&&pendingStore.week===number)return;
    const token=++storeGeneration,g=generation;
    if(force){api.invalidate();storeViews.delete(id+':'+number);}
    pendingStore={id,week:number,token};homeBusy(true,id);
    const current=()=>g===generation&&token===storeGeneration&&number===week&&page==='home';
    try{
      let next;
      if(!force&&id==='brea'&&['brea','brea-weekly-test-20261109'].includes(site.code)&&loadedWeek===number)next={ready:true,connected:true};
      else next=await readStore(id,number,{force,isCurrent:current});
      if(!current())return;
      resetPhotos();
      if(id==='brea'&&next.all){site=next.site;all=next.all;tasks=next.tasks;requests=next.requests;dailyItems=next.dailyItems;dailyError=next.dailyError||'';activeOrigin=next.origin;activeSchedule=next.schedule;loadedWeek=number;actions=AWSActions({api,session:{...session,schedule_id:activeSchedule},site,refresh:()=>selectSite('brea',{force:true}),onError:error,getTasks:()=>all,week:()=>week});}
      else if(id==='brea'&&(next.sourceOnly||!next.connected)){site=next.site||site;activeSchedule=null;loadedWeek=null;all=[];tasks=[];requests=[];dailyItems=[];actions=null;}
      chosenSite=id;storeScope=next;history.replaceState(null,'',link('index.html'));document.dispatchEvent(new Event('aloha:route-state'));navigation();renderHome();chatChanged();
    }catch(e){if(current())error(e)}
    finally{if(current()){pendingStore=null;homeBusy(false)}}
  }
  function renderOtherStore(entries){
    const chosen=entries.find(s=>s.id===chosenSite),c=storeScope,connected=c.ready&&c.connected;
    if(c.sourceOnly){renderArchiveStore(entries,chosen,c);return}
    const label=!c.ready?'':connected?'':c.registered?'공정표 자료 필요':'자료 준비 중';
    const displayed=entries.map(s=>s.id===chosenSite?{...s,connected,count:s.actionsKnown?s.count:connected&&Array.isArray(c.all)?c.all.filter(t=>AlohaTaskSummary.pending(t,c.requests)).length:s.count}:s);
    AWSMap.draw(displayed,chosenSite,selectSite);
    renderMapTotals();
    $('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone;
    $('#selected-status').textContent=label;$('#selected-status').hidden=!label;$('#selected-week').textContent=connected?'제'+week+'주':'—';$('#selected-gantt').textContent=connected?c.all.length+'개 작업':'—';
    $('#selected-hint').innerHTML=connected?homeHint(c.all,c.tasks,c.requests):esc(c.reason||'');
    selectedTaskCounts(c.all||[],c.tasks||[],connected);renderMapTotals();
    if(connected&&AWSStoreChat.match(chosenSite,sites,aliasDefault())?.pending_actions)renderMapSummary();
    const photo=$('.selected-photo');photo.removeAttribute('src');photo.hidden=true;$('.selected-empty')?.remove();$('.selected-photo-label')?.remove();
    const latest=connected?DailyPhoto?.latest(c.dailyItems,{start:c.start,end:c.end}):null;
    if(latest){photo.insertAdjacentHTML('afterend','<div class="selected-photo-label">'+esc(DailyPhoto.homeLabel(latest))+'</div>');image(latest.photoId,photo,c.site.code);}
    else photo.insertAdjacentHTML('afterend','<div class="selected-empty">'+(connected?(c.dailyError?'현장 사진을 불러오지 못했습니다.':'선택한 주차의 현장 사진이 없습니다.'):esc(label))+'</div>');
    const open=$('#open-site'),canOpen=connected||siteChatAllowed(c.site);open.onclick=null;open.textContent=canOpen?'매장 열기 →':'세부 자료 없음';open.setAttribute('aria-disabled',String(!canOpen));if(canOpen)open.href=link('00-site-overview.html');else open.removeAttribute('href');
    $('.map-note').textContent='매장 위치 · Natural Earth'+(AWSStoreChat.mappable(chosen)?'':' 선택 매장의 위치가 미등록되어 지도 핀은 표시하지 않습니다.');
    $('.brea-management').innerHTML='<div class="summary-heading"><h2>'+esc(chosen.name)+' 현황</h2><span>'+esc(label)+'</span></div>'+(connected?'<p>보고 주차: '+esc(c.start)+' / 이번 주 작업 '+c.tasks.length+'개</p><div class="summary-detail-grid">'+c.tasks.map(t=>'<section><h3>'+esc(t.task_name)+'</h3><p>'+esc(t.planned_start)+' – '+esc(t.planned_finish)+'</p><p>'+esc(labels[t.status]||t.status)+'</p></section>').join('')+'</div>':'<p>'+esc(c.reason||'자료 확인 중…')+'</p>');
    document.querySelectorAll('.footer,.home-footer,.demo').forEach(el=>{if(!el.closest('.demo-dialog'))el.innerHTML='<span>'+esc(chosen.name)+' · '+esc(label)+'</span><span>ALO YOGA / STORE PROJECTS</span>'});
  }
  function renderArchiveStore(entries,chosen,c){
    const v=c.source;selectedTaskCounts([],[],false);
    AWSMap.draw(entries,chosenSite,selectSite);
    renderMapTotals();
    $('#selected-name').textContent=chosen.name;$('#selected-city').textContent=chosen.city||chosen.timeZone;
    $('#selected-status').textContent='';$('#selected-status').hidden=true;$('#selected-week').textContent='공정표 미등록';$('#selected-gantt').textContent='공정표 미등록';
    $('#selected-hint').textContent='원본 사진 '+v.photo_count.toLocaleString()+'장과 영역 분석 JSON '+v.json_count.toLocaleString()+'개를 확인했습니다. 사진 날짜·자료 종류를 AI에게 질문할 수 있습니다.';
    const photo=$('.selected-photo');photo.removeAttribute('src');photo.hidden=true;$('.selected-empty')?.remove();photo.insertAdjacentHTML('afterend','<div class="selected-empty">AWS 원본 사진 '+v.photo_count.toLocaleString()+'장 보관</div>');
    const open=$('#open-site'),canOpen=siteChatAllowed(c.site);open.onclick=null;open.textContent=canOpen?'매장 열기 →':'세부 자료 없음';open.setAttribute('aria-disabled',String(!canOpen));if(canOpen)open.href=link('00-site-overview.html');else open.removeAttribute('href');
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
    const progress=ganttProgress(),today=progress.date,progressLabel=progress.basis==='demo'?reportText('진행 기준','Progress as of'):reportText('현장 오늘','Today at site');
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
    warmTasks(rows);
    if(selected)return detail(selected,$('.main > .panel'),true);$('.main > .panel').innerHTML='<p>해당 주차의 작업이 없습니다.</p>';
  }
  function reviewPeriod(){
    if(reviewRange!=='current')return {start:start(),end:finish(),week};
    const date=ganttProgress().date,value=Date.parse(date||'');
    if(!Number.isFinite(value))return {start:null,end:null,week:null};
    const first=value-((new Date(value).getUTCDay()+6)%7)*day;
    return {start:iso(first),end:iso(first+6*day),week:Math.floor((first-Date.parse(activeOrigin))/(7*day))+1};
  }
  function syncReviewURL(){
    scope=filter==='done'?'completed':filter==='review'?'pending':reviewRange==='all'?'all':'week';
    history.replaceState(null,'',link('01-hq-review.html')+'&scope='+scope+'&range='+reviewRange+'&filter='+filter+'&lane='+reviewLaneFilter+(filter==='done'&&reviewRange==='all'?'#completed-week-'+week:''));
    document.dispatchEvent(new Event('aloha:route-state'));
  }
  function bindReviewQueueToggle(){
    const panel=$('.review'),queue=$('.queue'),heading=$('.queue-title');
    if(!panel||!queue||!heading)return;
    queue.id='review-task-queue';
    if(!$('#review-queue-toggle'))heading.insertAdjacentHTML('afterbegin','<button type="button" id="review-queue-toggle" class="review-queue-toggle" aria-controls="review-task-queue"><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="3" y="3.5" width="14" height="13" rx="2.2"/><path d="M7.5 3.5v13"/><path d="M4.5 5h1.5v10H4.5z" fill="currentColor" fill-opacity=".12" stroke="none"/></svg></button>');
    const button=$('#review-queue-toggle');
    const apply=()=>{
      const collapsed=panel.classList.contains('review-queue-collapsed'),label=collapsed?'작업 목록 펼치기':'작업 목록 접기';
      queue.hidden=false;button.setAttribute('aria-expanded',String(!collapsed));button.setAttribute('aria-controls','task-list');button.setAttribute('aria-label',label);button.title=label;
    };
    button.onclick=()=>{panel.classList.toggle('review-queue-collapsed');apply()};apply();
  }
  function renderReview(keepSelection=false){
    $('.heading h1').textContent=siteTitle();$('.heading p').textContent='';
    if(!['schedule','review','done'].includes(filter))filter=scope==='completed'?'done':scope==='pending'?'review':site.lifecycle_status==='closed'?'done':'review';
    const period=reviewPeriod(),pool=reviewRange==='all'?all:all.filter(t=>period.start&&t.planned_start&&t.planned_finish&&t.planned_start<=period.end&&t.planned_finish>=period.start);
    const counts=Object.fromEntries(AWSView.groups.map(g=>[g.key,pool.filter(t=>AWSView.group(t,requests)===g.key).length]));
    const needsReview=pool.filter(t=>AWSView.reviewLane(t,requests)==='needs'),returned=pool.filter(t=>AWSView.reviewLane(t,requests)==='returned');
    const base=pool.filter(t=>AWSView.group(t,requests)===filter);
    const rows=base;
    $('.review-routes').innerHTML='<div class="review-route-heading"><h2>작업 처리 상태</h2><button type="button" class="secondary" data-request-history aria-haspopup="dialog">일정·작업 변경 요청</button></div>';
    $('#daily-surface-review')?.remove();
    if(site.role==='viewer')$('[data-request-history]').style.display='none';else $('[data-request-history]').onclick=actions.requestList;
    selected=keepSelection&&all.some(t=>t.id===selected)?selected:rows.some(t=>t.id===selected)?selected:filter==='done'&&reviewRange==='all'?rows.find(t=>completedWeek(t)===week)?.id:(rows.find(t=>filter==='review'&&AWSView.reviewLane(t,requests)===reviewLaneFilter)||rows.find(pending)||rows[0])?.id;
    const card=t=>'<button class="task '+(selected===t.id?'selected':'')+'" data-task="'+esc(t.id)+'" aria-current="'+(selected===t.id)+'"><div class="task-body">'+(photoFor(t)?'<img data-file="'+esc(photoFor(t))+'" alt="">':'<span class="task-no-thumb" aria-hidden="true">'+(t.status==='confirmed'?'✓':'—')+'</span>')+'<div class="task-copy"><div class="task-meta"><span class="task-id">'+(AWSView.reviewLane(t,requests)==='needs'?'<span class="task-attention-dot" role="img" aria-label="확인 필요"></span>':'')+'ID '+esc(t.source_task_id)+'</span>'+sourceChip(t)+'</div><div class="task-name">'+esc(t.task_name)+'</div><div class="task-date"><span>'+short(t.planned_start)+' – '+short(t.planned_finish)+'</span>'+(AWSView.taskWeekRange(t,activeOrigin)?'<span class="task-week-range">'+esc(AWSView.taskWeekRange(t,activeOrigin))+'</span>':'')+'</div></div><div class="task-bottom">'+tag(t)+'</div></div></button>';
    const groupLabels={schedule:'일정·계획',review:'확인·보완',done:'완료 이력'};
    const rangeMenu='<div class="review-queue-range queue-title-label" role="group" aria-label="조회 기간">'+[['all','전체'],['current','이번 주'],['custom','주차 지정']].map(([key,label])=>'<button type="button" data-range="'+key+'" aria-pressed="'+(reviewRange===key)+'">'+label+'</button>').join('')+'</div>';
    const reviewGroups=()=>[['needs',reportText('확인 필요','Needs review'),needsReview],['returned',reportText('보완 필요','Correction required'),returned]].map(([key,label,items])=>'<section class="review-lane-group" data-review-lane="'+key+'"><h3 class="completed-week-title review-lane-title"><span>'+label+'</span><small>'+items.length+reportText('건',' tasks')+'</small></h3>'+(items.length?items.map(card).join(''):'<p class="review-empty">'+reportText('해당 작업이 없습니다.','No tasks in this section.')+'</p>')+'</section>').join('');
    $('.queue').innerHTML='<div class="queue-title">'+rangeMenu+'</div>'+(reviewRange==='custom'?'<label class="review-week-chooser"><span>주차 지정</span><select data-review-week aria-label="조회 주차">'+weekOptions()+'</select></label>':'')+'<div class="review-queue-groups" role="group" aria-label="작업 상태">'+AWSView.groups.map(g=>'<button type="button" data-filter="'+g.key+'" aria-pressed="'+(filter===g.key)+'">'+groupLabels[g.key]+' <span>'+counts[g.key]+'</span></button>').join('')+'</div><div id="task-list">'+(filter==='review'?reviewGroups():filter==='done'&&reviewRange==='all'?completedGroups(rows,card):(rows.map(card).join('')||'<p class="review-empty">이 조건에 해당하는 작업이 없습니다.</p>'))+'</div>';
    bindReviewQueueToggle();window.AlohaPunchIntegration?.renderPanels();
    $('.queue').querySelectorAll('[data-range]').forEach(b=>b.onclick=()=>{reviewRange=b.dataset.range;selected=null;const next=reviewPeriod();if(reviewRange==='current'&&next.week>=1&&next.week<=weekCount()&&week!==next.week){week=next.week;syncReviewURL();return load()}syncReviewURL();renderReview()});
    $('.queue').querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{filter=b.dataset.filter;selected=null;syncReviewURL();renderReview()});
    const picker=$('.queue').querySelector('[data-review-week]');if(picker){picker.value=String(week);picker.onchange=()=>changeWeek(picker.value)}
    $('#task-list').querySelectorAll('[data-task]').forEach(b=>b.onclick=()=>{selected=b.dataset.task;analysisView='analysis';$('#task-list').querySelectorAll('[data-task]').forEach(row=>{row.classList.toggle('selected',row.dataset.task===selected);row.setAttribute('aria-current',String(row.dataset.task===selected))});detail(selected,$('#detail'))});images($('#task-list'));if(filter==='done'&&reviewRange==='all')focusCompletedWeek();
    if(filter==='review'){const list=$('#task-list'),group=list.querySelector('[data-task="'+selected+'"]')?.closest?.('.review-lane-group');if(group)list.scrollTop+=group.getBoundingClientRect().top-list.getBoundingClientRect().top;}
    warmTasks(rows);$('#task-list').querySelectorAll('[data-task]').forEach(b=>b.onpointerenter=b.onfocus=()=>preloadTask(rows.find(t=>t.id===b.dataset.task)).catch(()=>{}));
    if(selected)return detail(selected,$('#detail'));$('#detail').innerHTML='<p class="review-empty">이 조건에 해당하는 작업이 없습니다.</p>';
  }
  function timeline(items,limit=5){
    const rows=AWSView.timelineRows(items,limit);
    if(!rows.length)return '<p class="review-empty">아직 작업·검토 이력이 없습니다.</p>';
    return '<p class="history-order">시간순 · 과거 → 최근 · 위에서 아래로</p><ol class="task-timeline chronological">'+rows.map(row=>{const e=row.event;return '<li class="history-event-'+esc(e.event_type)+'"><i aria-hidden="true">'+String(row.position).padStart(2,'0')+'</i><div class="history-entry"><div class="history-entry-top"><time datetime="'+esc(row.display_at)+'">'+esc(stamp(row.display_at))+'</time>'+(row.demo_time?'<span class="history-time-kind">시연 일시</span>':'')+'</div><b>'+esc(row.label||eventLabels[e.event_type]||e.event_type)+'</b>'+(e.body?'<p>'+esc(e.body)+'</p>':'')+(['submission','resubmission'].includes(e.event_type)?(e.files||[]).filter(f=>f.kind==='photo'&&f.id).map(f=>'<div class="history-photo" style="max-width:180px;margin:10px 0">'+figure(f.id,'제출 사진',stamp(e.details?.captured_at||e.occurred_at))+'</div>').join(''):'')+(row.demo_time?'<details class="history-recorded"><summary>실제 기록 시각</summary><time datetime="'+esc(row.recorded_at)+'">'+esc(stamp(row.recorded_at))+'</time></details>':'')+'</div></li>'}).join('')+'</ol>';
  }
  async function detail(id,container,compact=false){
    if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}const dg=++detailGeneration,g=generation;const snapshot=all.find(t=>t.id===id);if(container.dataset.task!==id){container.dataset.task=id;container.innerHTML=snapshot?'<div class="detail-head"><h2>'+esc(snapshot.task_name)+'</h2>'+tag(snapshot)+'</div><p>'+short(snapshot.planned_start)+' – '+short(snapshot.planned_finish)+'</p><div class="detail-skeleton" aria-hidden="true"></div>':''}container.dataset.loaded='false';container.setAttribute('aria-busy','true');
    try{
      const range=taskVisionRange;
      const speculativeRange=!compact&&snapshot?.processing_route==='ai'?range(snapshot):null;
      const reportRequest=speculativeRange?(material?Promise.resolve(material):api.reportInput(site.code,activeSchedule,start())):null;
      const visionRequest=speculativeRange?Promise.allSettled([reportRequest,loadTaskVisionRecords(snapshot,speculativeRange)]):null;
      const [t,h]=await Promise.all([api.taskDetail(site.code,activeSchedule,id,detailWeek()),api.history(site.code,activeSchedule,id)]);
      if(dg!==detailGeneration||g!==generation||id!==selected)return;
      let visionItems=[],visionError='',detailMaterial=material;
      if(!compact&&t.processing_route==='ai'){
        const actualRange=range(t),sameRange=speculativeRange&&speculativeRange.date_from===actualRange.date_from&&speculativeRange.date_to===actualRange.date_to;
        const results=await (sameRange?visionRequest:Promise.allSettled([reportRequest||(!detailMaterial?api.reportInput(site.code,activeSchedule,start()):Promise.resolve(detailMaterial)),loadTaskVisionRecords(t,actualRange)]));
        if(results[0].status==='fulfilled'){detailMaterial=results[0].value;if(dg===detailGeneration&&g===generation&&id===selected)material=detailMaterial}
        if(results[1].status==='fulfilled')visionItems=results[1].value.items||[];else visionError='AI 일일 조회를 사용할 수 없습니다.';
        if(results[0].status==='rejected'&&results[1].status==='fulfilled'&&!visionItems.length)visionError='AI 작업 자료를 불러올 수 없습니다.';
      }
      if(dg!==detailGeneration||g!==generation||id!==selected)return;
      const sub=t.latest_submission,m=detailMaterial?.tasks?.find(x=>x.task_id===id),series=m?.analyses||[],photos=sub?.files||[],request=requests.filter(r=>r.task_id===id);
      const reviewed=h.items.filter(e=>['review_accept','review_reject','completion_confirm'].includes(e.event_type)).at(-1),completed=h.items.filter(e=>e.event_type==='completion_confirm').at(-1);
      const resubmissionInfo=AWSView.resubmission?.(t);
      const resubmissionNote=resubmissionInfo?'<section class="review-resubmission-note" role="note"><strong>'+reportText('완료 후 재보고','Resubmitted after completion')+'</strong><p>'+reportText('이전에 본사에서 완료 확인한 작업입니다. 기존 완료 기록과 이번 제출·검토는 별도 회차로 보관합니다.','HQ previously confirmed completion. The prior completion and this new submission/review remain separate records.')+'</p><p>'+reportText('이전 완료 확인 · ','Previously completed · ')+esc(stamp(resubmissionInfo.completed_at))+'</p>'+(resubmissionInfo.progress_decrease?'<p>'+reportText('진행률 하락 확인 · 직전 보고 ','Confirmed progress decrease · Previous report ')+esc(resubmissionInfo.previous_progress_percent)+'% → '+esc(resubmissionInfo.progress_percent)+'%</p>':'')+'</section>':'';
      const facts='<dl class="task-facts"><div><dt>계획 시작</dt><dd>'+short(t.planned_start)+'</dd></div><div><dt>계획 종료</dt><dd>'+short(t.planned_finish)+'</dd></div>'+(t.status==='confirmed'&&completed?'<div><dt>완료 확인일</dt><dd>'+esc(stamp(completed.occurred_at))+'</dd></div>':'')+'<div><dt>최근 본사 검토</dt><dd>'+esc(reviewed?stamp(reviewed.occurred_at):'아직 없음')+'</dd></div></dl>';
      const extensions=request.map(r=>'<section class="panel-extension"><h3>일정·작업 변경 요청 <span class="pill amber">'+esc(actions.statusLabel(r.status))+'</span></h3><h4>'+esc(r.task_name)+'</h4><p>'+esc(r.reason)+'</p>'+(!compact?'<div class="request-inline-review" data-request-review="'+esc(r.id)+'"><p class="detail-note">'+reportText('변경 요청 확인 중…','Loading change request…')+'</p></div>':'')+'<button class="secondary" data-request="'+esc(r.id)+'">변경 내용·대화 보기 →</button></section>').join('');
      if(compact){
        container.innerHTML='<div class="task-panel-kicker">선택한 작업 · ID '+esc(t.source_task_id)+'</div><div class="task-panel-heading"><h3>'+esc(t.task_name)+'</h3>'+tag(t).replace('group-'+AWSView.group(t,requests),tone(t))+'</div>'+facts+(sub?'<p class="detail-note">'+reportText('현장 담당자 보고 · 진행률 ','Field-reported progress · ')+esc(sub.details.progress_percent)+'%</p>':'')+(photoFor(t)?'<figure class="photo panel-photo"><img data-file="'+esc(photoFor(t))+'" alt="'+esc(t.task_name)+' 증빙 사진"><figcaption>'+(sub?'촬영 · '+esc(stamp(sub.details.captured_at)):'AI 관측 사진')+'</figcaption></figure>':'<p class="no-photo">아직 연결된 증빙 사진이 없습니다.</p>')+'<section class="task-panel-history"><h4>작업·검토 이력</h4>'+timeline(h.items)+'</section>'+extensions+'<div class="buttons"><a class="secondary" href="'+link('01-hq-review.html',id)+'">사진·검토 상세 →</a></div>';
      }else{
        const evidence=AWSView.source(t)==='ai'?'AI 분석 작업 · 카메라 분석 자료':(t.handoffs||[]).length?reportText('현장 증빙 제출 필요','Site evidence required'):sub?'현장 담당자 제출 · '+sub.details.attempt+'차':'현장 제출 대상 · 증빙 미제출';
        let body='<div class="detail-head"><h2>'+esc(t.task_name)+'</h2>'+tag(t)+'</div><div class="detail-sub">ID '+esc(t.source_task_id)+' · 계획 '+short(t.planned_start)+' – '+short(t.planned_finish)+'</div><div class="review-evidence-source">'+sourceChip(t)+'<span>'+evidence+'</span></div>';
        if(t.latest_review?.event_type==='review_reject')body+='<section class="review-return" id="rejection-reason"><div class="review-return-head"><strong>반려 사유</strong><span>본사 · '+esc(stamp(t.latest_review.occurred_at))+'</span></div><p data-no-translate>'+esc(t.latest_review.body)+'</p></section>';
        body+=(t.handoffs||[]).map(x=>'<section class="review-return"><strong>현장 확인 요청</strong><p>'+esc(x.body)+'</p></section>').join('');

        const comparisonItems=t.processing_route==='ai'?[...visionItems,...visionSeriesItems(series,t,visionItems)]:visionItems;
        if(series.length&&!visionItems.length&&t.processing_route!=='ai'){
          body+='<div class="photo-tabs"><button id="analysis-view-tab" class="'+(analysisView==='analysis'?'active':'')+'">원본·분석 결과</button><button id="timeline-view-tab" class="'+(analysisView==='timeline'?'active':'')+'">사진 비교</button></div>';
          body+=series.map(s=>{const latest=s.observations.at(-1),first=s.observations[0];return '<section><p class="detail-note">'+esc(s.region+' / '+s.view_key)+'</p><div class="photo-grid analysis">'+(analysisView==='timeline'?figure(first.photo_file_id,'기준 사진',first.date)+figure(latest.photo_file_id,'최근 사진',latest.date):figure(latest.photo_file_id,'원본 · 분석 적용 전',latest.date)+(latest.overlay_file_id?figure(latest.overlay_file_id,'AI 분석 표시 · 같은 사진',latest.date):'<p class="review-no-photo">연결된 오버레이가 없습니다.</p>'))+'</div><div class="metrics">'+Object.entries(latest.values).map(([key,n])=>'<div class="metric"><div class="metric-label">'+esc(latest.labels?.[key]||key)+'</div><div class="metric-value numeric">'+Number(n).toFixed(2)+'%</div></div>').join('')+'</div></section>'}).join('');
          body+='<p class="detail-note">설치 ÷ (설치 + 미설치), 인식 불가 제외 · 관측 결과 수락과 완료 확인은 구분합니다.</p>';
        }
        if(t.processing_route==='ai')body+=visionDailyPanel(comparisonItems,visionError,t.surface_type,t);
        if(sub){const fieldBody='<div class="photo-grid '+(photos.length===1?'single':'')+'">'+photos.map(f=>figure(f.id,'최근 제출 사진 · '+sub.details.attempt+'차',stamp(sub.details.captured_at))).join('')+'</div><div class="report-text"><span>현장 담당자 보고 · 진행률 '+esc(sub.details.progress_percent)+'%</span><p>'+esc(sub.body||'')+'</p></div>';body+=AWSView.source(t)==='ai'?'<details data-field-supplement><summary>현장 보충 자료 · '+(sub.details.fixture_batch?'DEMO/시연 · ':'')+esc(sub.details.attempt)+'차</summary>'+fieldBody+'</details>':fieldBody;}
        if(!series.length&&!sub&&!visionItems.length)body+='<div class="review-no-photo">이 작업에 등록된 사진·분석 자료가 없습니다. 일정과 현재 이력부터 확인할 수 있습니다.</div>';
        const obs=(t.observations||[]).filter(o=>o.status==='observed'&&(scope!=='week'||o.observation_date>=start()&&o.observation_date<=finish()));
        const ai=t.ai_review,aiSource=ai?.can_review&&ai.source;
        const targets=[...(sub?[{id:sub.id,kind:'target_event_id',label:'현장 제출 '+sub.details.attempt+'차 · '+sub.details.progress_percent+'%'}]:[]),...obs.map(o=>({id:o.id,kind:'observation_id',label:'AI '+o.target_key+' / '+o.view_key+' · '+o.observation_date})),...(aiSource?[{id:aiSource.daily_record_id,kind:'daily_record_id',source:{...aiSource},label:'AI '+(ai.observation_date||'')+' · '+Number(ai.installed_percent).toFixed(2)+'%'}]:[])];
        if(t.status==='rejected')body+='<p class="review-waiting-note">반려 대기 · 현장 보완 및 재제출을 기다리고 있습니다.</p>';
        if(site.role==='hq'&&targets.length&&t.status!=='confirmed'&&t.status!=='rejected'){
          const fullReport=sub?.details.progress_percent===100||aiSource&&ai.installed_percent>=90;
          const blocked=fullReport&&request.some(r=>r.status==='pending');
          const positive=fullReport?'<button class="confirm-button" id="complete"'+(blocked?' disabled':'')+'>'+reportText('완료 확인','Confirm completion')+'</button>':'<button class="primary" id="accept">'+(sub?'제출 내용 수락':'관측 결과 수락')+'</button>';
          body+='<div class="actions">'+(fullReport?'':'<span class="action-note">관측·증빙 수락과 작업 완료 확인은 별도로 기록합니다.</span>')+'<div class="buttons"><button class="secondary" id="reject">'+reportText('반려','Reject')+'</button>'+positive+'</div></div>';
          if(blocked)body+='<p class="completion-blocked" role="status">'+reportText('변경 요청을 먼저 처리한 뒤 완료를 확인할 수 있습니다.','Resolve the pending change request before confirming completion.')+' <button type="button" class="secondary" data-request="'+esc(request.find(r=>r.status==='pending').id)+'">'+reportText('변경 요청 검토','Review change request')+'</button></p>';
        }
        body+=facts+extensions;
        body+='<section class="review-history"><div class="review-history-head"><h3>최근 작업·검토 이력</h3><button class="secondary" id="all-history">전체 이력 보기 →</button></div>'+timeline(h.items,3)+'</section>';
        container.innerHTML=body;
        for(const [selector,outcome] of [['#reject','reject'],['#accept','accept'],['#complete','complete']])container.querySelector(selector)?.addEventListener('click',()=>review(t,targets,outcome));
        container.querySelector('#all-history').onclick=()=>{const dialog=U.dialog('작업·검토 이력 · '+t.task_name,timeline(h.items,h.items.length),{wide:true});images(dialog.el)};
        container.querySelector('#analysis-view-tab')?.addEventListener('click',()=>{analysisView='analysis';detail(id,container)});
        container.querySelector('#timeline-view-tab')?.addEventListener('click',()=>{analysisView='timeline';detail(id,container)});
      }
      if(resubmissionNote)container.insertAdjacentHTML('afterbegin',resubmissionNote);
      container.querySelectorAll('[data-request]').forEach(b=>b.onclick=()=>actions.thread(b.dataset.request));
      container.querySelectorAll('[data-request-review]').forEach(anchor=>actions.mountRequestReview(anchor,request.find(r=>r.id===anchor.dataset.requestReview),t,h.items,()=>dg===detailGeneration&&g===generation&&id===selected));
      container.querySelectorAll('[data-daily-reject]').forEach(b=>b.onclick=()=>dailyReview(visionItems.find(x=>String(dailyId(x))===b.dataset.dailyReject)));images(container);container.dataset.loaded='true';container.setAttribute('aria-busy','false');if(!compact&&t.processing_route==='ai')detailPollTimer=setTimeout(()=>{detailPollTimer=null;if(document.visibilityState==='visible'&&g===generation&&dg===detailGeneration&&id===selected)detail(id,container,false)},30000);
    }catch(e){if(dg===detailGeneration){container.innerHTML='<p role="alert">'+esc(e.message)+'</p>';container.dataset.loaded='error';container.setAttribute('aria-busy','false');error(e)}}
  }
  function review(task,targets,outcome="accept"){
    const pendingChange=()=>requests.some(r=>r.task_id===task.id&&r.status==='pending');
    const choices=target=>{
      if(target?.kind==='daily_record_id'){
        const ai=task.ai_review,source=ai?.source;
        if(!ai?.can_review||!source||!['daily_record_id','candidate_id','selection_version','raw_result_sha256'].every(key=>source[key]===target.source?.[key]))return [];
        if(ai.installed_percent>=90)return ai.can_complete&&!pendingChange()?[['complete','작업 완료 확인'],['reject','반려 · 재제출 요청']]:[['reject','반려 · 재제출 요청']];
        return ai.can_accept?[['accept','관측 결과 수락'],['reject','반려 · 재제출 요청']]:[['reject','반려 · 재제출 요청']];
      }
      return target?.kind==='target_event_id'&&target.id===task.latest_submission?.id&&task.latest_submission?.details?.progress_percent===100
        ?pendingChange()?[['reject','반려 · 재제출 요청']]:[['complete','작업 완료 확인'],['reject','반려 · 재제출 요청']]
        :[['accept',target?.kind==='observation_id'?'관측 결과 수락':'제출 내용 수락'],['reject','반려 · 재제출 요청']];
    };
    const d=U.dialog('본사 검토 · '+task.task_name,'<form class="live-form" id="aws-review"><label>검토 대상<select name="target">'+targets.map((x,i)=>'<option value="'+i+'">'+esc(x.label)+'</option>').join('')+'</select></label><label>결정<select name="outcome"></select></label><label>사유<textarea name="body" maxlength="4000"></textarea></label><p role="alert"></p><button class="primary">검토 기록 저장</button></form>');
    const f=d.el.querySelector('form'),id=crypto.randomUUID();
    const updateDecision=(preferred=f.elements.outcome.value)=>{
      const allowed=choices(targets[Number(f.elements.target.value)]);
      f.elements.outcome.innerHTML=allowed.map(([value,label])=>'<option value="'+value+'">'+label+'</option>').join('');
      f.elements.outcome.value=allowed.some(([value])=>value===preferred)?preferred:allowed[0][0];
      f.elements.body.required=f.elements.outcome.value==='reject';
    };
    const preferred=targets.findIndex(target=>choices(target).some(([value])=>value===outcome));if(preferred>=0)f.elements.target.value=String(preferred);
    f.elements.target.onchange=()=>updateDecision();f.elements.outcome.onchange=()=>f.elements.body.required=f.elements.outcome.value==='reject';updateDecision(outcome);
    f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{
      const target=targets[Number(f.elements.target.value)],decision=f.elements.outcome.value;
      if(!target||!choices(target).some(([value])=>value===decision))throw Error('검토 대상과 결정을 다시 확인해 주세요.');
      const body=f.elements.body.value;
      if(target.kind==='daily_record_id'){
        const binding={candidate_id:target.source.candidate_id,expected_selection_version:target.source.selection_version,raw_result_sha256:target.source.raw_result_sha256};
        if(decision==='reject')await api.dailyReview(site.code,target.id,{id,...binding,outcome:decision,body,task_id:task.id});
        else await api.review(site.code,activeSchedule,task.id,{id,...binding,outcome:decision,daily_record_id:target.id,body});
      }else await api.review(site.code,activeSchedule,task.id,{id,outcome:decision,[target.kind]:target.id,body});d.close();await load();
    }catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
  }
  function dailyReview(item){
    if(!item||!canReviewDaily())return;
    const dailyRecordId=dailyId(item),candidateId=dailyCandidateId(item),d=U.dialog('일일 분석 반려','<form class="live-form" id="aws-daily-review"><p>선택한 날짜의 전체 표면 분석과 연결된 자동 관측 효력을 제외합니다. 원본 사진과 JSON은 보존됩니다.</p><label>반려 사유<textarea name="body" maxlength="4000" required></textarea></label><p role="alert"></p><button class="primary">반려 · 현장 확인 요청</button></form>');
    const f=d.el.querySelector('form');f.onsubmit=async e=>{e.preventDefault();const body=f.elements.body.value.trim();if(!body){f.querySelector('[role=alert]').textContent='반려 사유를 입력하세요.';f.elements.body.focus();return}e.submitter.disabled=true;try{await api.dailyReview(site.code,dailyRecordId,{id:crypto.randomUUID(),candidate_id:candidateId,expected_selection_version:item.selection_version??item.expected_selection_version,raw_result_sha256:item.raw_result_sha256,outcome:'reject',body,task_id:selected});d.close();await load();U.toast('AI 분석을 반려하고 현장 확인을 요청했습니다.')}catch(error){if(error.status===409){d.close();await load();U.toast('일일 분석이 변경되어 최신 자료를 다시 불러왔습니다.')}else{f.querySelector('[role=alert]').textContent=error.message;f.querySelector('button').disabled=false}}};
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
    const reason=String(x.reason||'').replace(/^(?:\[시연·합성 자료\]\s*){2,}/,'[시연·합성 자료] ');
    const work=x.request_type==='work',kind={work:'작업 내용 변경',schedule:'일정 변경',extension:'기간 연장'}[x.request_type]||'기간 연장';
    const status={pending:'승인 대기',accepted:'승인',rejected:'반려'}[x.status]||x.status;
    return '<p><b>'+esc(x.task_name)+'</b><br>'+esc(kind)+' · '+esc(status)+' · '+(x.application_status==='applied'?'적용 완료':'미적용')+'<br>'+esc(work?x.proposed_work:((x.proposed_start||'')+' — '+(x.proposed_finish||'')))+'<br>'+esc(reason)+'</p>';
  }
  function reportTaskLink(t){
    const live=all.find(row=>row.id===t.task_id)||{...t,id:t.task_id};
    const route=AWSView.reportTaskRoute(live,requests);
    return link('01-hq-review.html',t.task_id)+(session?.role==='field'?'':'&'+new URLSearchParams(route));
  }
  function reportEvidenceCell(t){
    const e=AWSView.reportEvidence(t),live=all.find(row=>row.id===t.task_id);
    const parts=[];
    if(e.photos)parts.push(reportText('현장 제출 사진 ','Submitted photos: ')+e.photos+reportText('장',''));
    if(e.analyses)parts.push(reportText('AI 작업 분석 ','Task analyses: ')+e.analyses+reportText('건',''));
    let main=parts.join(' · ')||reportText('이번 주 작업 증빙 미제출','No task evidence for this week');
    let detail=e.photos||e.analyses?(t.review_basis==='past_demo_auto_accept'?reportText('과거 시연 제출본 · 자동 수락','Past demo submission · auto-accepted'):e.reviewed?reportText('이 제출본 · 본사 검토 완료','This submission: reviewed'):reportText('이 제출본 · 수락 기록 없음','This submission: no acceptance record')):reportText('보고 기간에 촬영된 작업사진·분석이 연결되지 않았습니다.','No task photo or analysis dated within this reporting week is linked.');
    if(e.supplement)detail=reportText('유효한 AI 관측이 없어 현장 사진 보완 필요','Add a site photo: no valid AI observation');
    const capture=live?.latest_submission?.details?.captured_at;
    if(!e.photos&&!e.analyses&&capture){
      const date=new Date(capture),stamp=Number.isNaN(date.getTime())?'':new Intl.DateTimeFormat('en-CA',{timeZone:site.timezone||'UTC',year:'numeric',month:'2-digit',day:'2-digit'}).format(date);
      if(stamp&&(stamp<material.period_start||stamp>material.period_end))detail+=reportText(' 최근 제출 사진: ',' Latest submitted photo: ')+stamp+reportText(' (보고 기간 밖)',' (outside this week)');
    }
    if(live)detail+=reportText(' · 현재 작업: ',' · Current task: ')+AWSView.status(live,requests);
    return '<a class="report-evidence-link" href="'+esc(reportTaskLink(t))+'">'+esc(main)+'</a><small class="report-evidence-note">'+esc(detail)+'</small>';
  }
  function reportDailyPhotos(m){
    const labels={analyzed:'AI 분석 완료',processing:'AI 처리 중',unanalyzed:'AI 미분석',held:'AI 분석 보류',rejected:'AI 분석 반려'};
    const weekdays=['일요일','월요일','화요일','수요일','목요일','금요일','토요일'];
    const rows=m.daily_site_photos||[],refs=m.daily_surface_references||[];
    const start=new Date(m.period_start+'T00:00:00Z');
    if(Number.isNaN(start.getTime()))return '<p class="empty-source">일일 사진 기간을 확인할 수 없습니다.</p>';
    return '<section class="report-section" id="daily-photos"><h3>일일 대표 사진과 AI 분석</h3><p>실제 카메라 사진을 우선 표시합니다. 빈 날짜의 AI 생성 시연 사진은 촬영 증빙이나 비전 분석 결과가 아닙니다.</p><div class="report-grid">'+Array.from({length:5},(_,i)=>{
      const day=new Date(start.getTime()+i*86400000),d=day.toISOString().slice(0,10),photo=AWSView.reportDailyPhoto(m,d);
      const heading='<b>'+esc(d)+' · <span>'+esc(weekdays[day.getUTCDay()])+'</span></b>';
      if(!photo)return '<article class="report-mini">'+heading+'<p>'+reportText(m.project_finish&&d>m.project_finish?'공사 기간 이후':'이 날짜의 카메라 사진 미수신',m.project_finish&&d>m.project_finish?'After the construction period':'Camera photo not received for this date')+'</p></article>';
      const source=photo.is_demo?reportText('AI 생성 시연 사진','AI-generated demo photo'):photo.source==='vision_selected'?'AI 선정 사진':photo.source==='vision_candidate'?'분석 후보 사진':photo.source==='daily_record'?'원본 일일 사진':'일일 사진 · 출처 확인 중';
      const state=photo.is_demo?reportText('비전 추론 미실행','Vision inference not run'):labels[photo.analysis_status]||'AI 상태 확인 중';
      const ref=photo.source==='vision_selected'&&photo.analysis_status==='analyzed'&&photo.daily_record_id&&refs.find(r=>r.date===d&&r.daily_record_id===photo.daily_record_id);
      const metrics=ref?Object.entries(ref.surfaces||{}).flatMap(([key,v])=>{
        const value=v?.installed_percent??(typeof v?.installed_fraction==='number'?v.installed_fraction*100:null);
        return !v?.held&&typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=100?[esc(key)+' '+esc(Number(value.toFixed(2)))+'%']:[];
      }):[];
      return '<article class="report-mini">'+heading+figure(photo.file_id,source,d)+'<p><span>'+esc(source)+'</span> · <span>'+esc(state)+'</span></p>'+(photo.is_demo?'<small class="report-evidence-note">'+reportText('시연일 기준 배치 · 원본 목업 장면 ','Placed for this demo date · source scene ')+esc(photo.source_scene_date)+reportText(' · 기존 장면 재사용',' · reused scene')+'</small>':'')+(metrics.length?'<p><span>AI 표면 관측</span> · '+metrics.join(' / ')+'</p>':'')+'</article>';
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
  function orderReportPreview(m){
    const body=$('#report-body'),overview=body.querySelector(':scope > .report-section'),schedule=body.querySelector('.all-weekly'),status=body.querySelector('#field-results'),change=body.querySelector('#delay-results'),next=body.querySelector('#next-work'),daily=body.querySelector('#daily-photos'),note=body.querySelector('.snapshot-note');
    const details=document.createElement('section');details.className='report-section';
    const tasks=[...m.tasks.filter(t=>t.processing_route==='ai'),...m.tasks.filter(t=>t.processing_route!=='ai')];
    details.innerHTML='<h3></h3><p>'+reportText('이번 주 간트의 작업별 사진과 검토 결과를 확인하세요. PDF의 하위 상세 구성은 생성된 보고서를 확인하세요.','See task photos and reviews for this week’s schedule. Check the generated PDF for its detailed sections.')+'</p>'+(tasks.length?'<div class="report-grid">'+tasks.map((t,i)=>'<article class="report-mini"><b>06.'+(i+1)+' '+esc(t.task_name)+'</b><span>'+esc(t.processing_route==='ai'?reportText('AI 관측 대상','AI observation'):reportText('현장 증빙','Site evidence'))+'</span><p>'+esc(short(t.planned_start)+'–'+short(t.planned_finish))+'</p><a href="'+esc(reportTaskLink(t))+'">'+(t.processing_route==='ai'?reportText('AI 분석·사진 검토 열기 →','Open AI analysis and photo review →'):reportText('작업별 검토 보기 →','View task details →'))+'</a></article>').join('')+'</div>':'<p class="empty-source">'+reportText('이번 주 작업이 없습니다.','No tasks are scheduled this week.')+'</p>');
    const entries=[[overview,'project-overview','01 프로젝트 개요','01 Project overview'],[schedule,'weekly-schedule','02 이번 주 일정','02 This week’s schedule'],[status,'field-results','03 작업 현황','03 Task status'],[change,'delay-results','04 일정·작업 변경 요청','04 Change requests'],[daily,'daily-photos','05 일일 현장 사진','05 Daily site photos'],[details,'task-details','06 작업별 상세','06 Task details'],[next,'next-work','07 다음 주 일정','07 Next week’s plan']];
    for(const [el,id,ko,en] of entries){if(!el)continue;el.id=id;el.querySelector('h3').textContent=reportText(ko,en);body.append(el)}
    if(note)body.append(note);
    body.querySelectorAll(':scope > .report-grid:empty').forEach(el=>el.remove());
    const index=$('.report-index');
    index.innerHTML='<h2>'+reportText('보고서 구성','Report contents')+'</h2>'+entries.filter(([el])=>el).map(([,id,ko,en])=>'<a href="#'+id+'">'+reportText(ko,en)+'</a>').join('')+'<p>'+reportText('PDF는 보고서 워커가 생성하며 본사 승인은 별도 단계입니다.','PDFs are generated by the report worker. Head office approval is a separate step.')+'</p>';
  }
  function reportManagerProgress(task){
    const photos=(task.photos||[]).filter(photo=>photo.report_eligible!==false&&typeof photo.progress_percent==='number'&&Number.isFinite(photo.progress_percent)&&photo.progress_percent>=0&&photo.progress_percent<=100);
    photos.sort((a,b)=>String(a.date||'').localeCompare(String(b.date||'')));
    const latest=photos.at(-1);
    return latest?latest.progress_percent+'%':reportText('수치 없음','No reported progress');
  }
  function renderReport(){
    $('.report-index a[href="#delay-results"]').textContent='일정·작업 변경 요청';
    $('.heading p').textContent='이번 주 작업과 현장 증빙을 모아 보고서를 확인합니다.';
    const m=material,analysed=m.tasks.filter(t=>t.source==='vision'),manager=m.tasks.filter(t=>t.source==='manager'),latest=reports.filter(r=>r.period_start===m.period_start&&r.report_file_id).sort((a,b)=>b.revision-a.revision)[0],photo=m.overview_site_photo;
    $('#report-body').innerHTML='<div class="report-kicker"><span>ALO YOGA · '+esc(name(site))+'</span><span class="tag neutral">보고서 자료 미리보기</span></div><h2>제'+week+'주 주간 공사 보고서</h2><div class="report-period">'+esc(m.period_start)+' – '+esc(m.period_end)+'</div><p class="report-intro">간트 작업 '+m.tasks.length+'개 · 현장 일별 사진 '+Array.from({length:5},(_,i)=>new Date(Date.parse(m.period_start)+i*86400000).toISOString().slice(0,10)).filter(d=>AWSView.reportDailyPhoto(m,d)).length+'장 (카메라 '+m.daily_site_photos.length+'장) · 작업 증빙 추가 필요 '+m.missing_task_ids.length+'개</p><section class="report-section"><h3>01 이번 주 진행 현황</h3><div class="evidence-strip">'+(photo?.file_id?figure(photo.file_id,'OxBlue 현장 원본',photo.date+(photo.is_current_week?'':' · 이전 수신 사진')):'<p class="empty-source">'+reportText('이 주차까지 수신된 OxBlue 현장 원본이 없습니다.','No OxBlue original received by this reporting week.')+'</p>')+'<div class="evidence-copy"><strong>현장 관측과 증빙</strong><p>비전 분석 작업 '+analysed.length+'개 · 현장 사진 제출 작업 '+manager.length+'개</p><a href="'+reportReviewLink()+'">작업별 사진·검토 보기 →</a></div></div></section><section class="report-section" id="field-results"><h3>02 현장 제출·검토 결과</h3><div class="report-grid">'+(manager.length?manager.map(t=>'<div class="report-mini"><b>'+esc(t.task_name)+'</b><span>'+esc(reportManagerProgress(t))+' · 사진 '+t.photos.length+'장</span><p>'+esc(t.review_basis==='past_demo_auto_accept'?'과거 시연 제출본 · 자동 수락':t.review_complete?'이 제출본 · 본사 검토 완료':'이 제출본 · 수락 기록 없음')+'</p></div>').join(''):'<p class="empty-source">선택한 주차에 연결된 관리자 사진이 없습니다.</p>')+'</div></section><div class="report-grid"><section class="report-section" id="delay-results"><h3>03 일정·작업 변경 요청</h3>'+(m.extension_requests.length?m.extension_requests.map(reportChange).join(''):'<p>이 보고 기간의 요청이 없습니다.</p>')+'</section><section class="report-section" id="next-work"><h3>04 다음 주 할 일</h3><ul class="next-list">'+m.next_week_tasks.map(t=>'<li>'+esc(t.task_name)+'</li>').join('')+'</ul></section></div><section class="report-section all-weekly"><h3>05 이번 주 간트 항목</h3><table><thead><tr><th>ID</th><th>작업</th><th>예정 일정</th><th>작업 증빙 · 검토 상태</th></tr></thead><tbody>'+m.tasks.map(t=>'<tr><td>'+esc(t.source_task_id)+'</td><td>'+esc(t.task_name)+'</td><td>'+short(t.planned_start)+'–'+short(t.planned_finish)+'</td><td>'+reportEvidenceCell(t)+'</td></tr>').join('')+'</tbody></table></section><p class="snapshot-note">이 화면은 보고서 입력 자료 미리보기입니다. PDF는 보고서 워커가 생성하며, 본사 승인 상태는 별도로 관리합니다.</p>';
    $('#report-body').insertAdjacentHTML('beforeend',reportDailyPhotos(m));
    orderReportPreview(m);reportJobs();images($('#report-body'));$('#create-final').disabled=creating||!m.ready_for_final;$('#create-report').disabled=creating;
    const pdfLink=$('#aws-report-file');pdfLink.hidden=!latest||site.role==='viewer';pdfLink.style.display=pdfLink.hidden?'none':'';
    if(latest&&!pdfLink.hidden){pdfLink.removeAttribute('href');const scopeGeneration=generation;fileURL(latest.report_file_id).then(url=>{if(scopeGeneration===generation)pdfLink.href=url}).catch(error);pdfLink.title='선택한 주차에 저장된 최신 '+(latest.mode==='final'?'최종본':'초안')+'을 엽니다. 새로 생성하지 않습니다.';}
    $('#report-state').textContent=site.role==='viewer'?'공정표 조회 연결 · 보고서 생성 권한과 현장 자료는 아직 연결되지 않았습니다.':m.ready_for_final?'최종 보고서 생성 가능 · 생성 후 본사 승인 필요':'자료 부족 · 초안 생성 가능 · 누락 작업 '+m.missing_task_ids.length+'개';
    if(m.report_reference_date)$('#report-state').textContent=reportText('진행 기준 ','Progress as of ')+m.report_reference_date+' · '+$('#report-state').textContent;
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
    return (row.mode==='final'?'<button type="button" class="primary" data-report-id="'+esc(row.id)+'" data-report-decision="accept" '+(row.stale?'disabled title="'+esc(reason)+'"':'')+'>'+reportText('본사 승인','Approve')+'</button>':'')+'<button type="button" class="secondary" data-report-id="'+esc(row.id)+'" data-report-decision="reject">'+reportText('반려','Reject')+'</button>'+(row.stale?'<small role="status">'+esc(reason)+'</small>':'');
  }
  function reportDecisionNote(row){
    if(row?.decision_outcome!=='reject'||!row.decision_reason)return '';
    return '<p class="report-week-note"><strong>'+reportText('반려 사유','Reason for rejection')+'</strong> · '+esc(row.decision_reason)+'</p>';
  }
  async function reportDecision(row,outcome){
    if(site.role!=='hq'||!row?.report_file_id||row.status!=='validated'||!['accept','reject'].includes(outcome)||outcome==='accept'&&(row.stale||row.mode!=='final'))return;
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
      else if(latest.mode!=='final')status.textContent=reportText('최종본을 생성한 뒤 승인하세요.','Generate a final report before approval.');
      else if(latest.stale)status.textContent=reportText('자료가 변경되어 승인할 수 없습니다. 새 보고서를 생성하세요.','Data changed. Generate a new report before approval.');
      else if(!input.ready_for_approval)status.textContent=reportText('미검토 작업 또는 부족한 자료가 있습니다. 작업 검토·보완 후 새 보고서를 생성하세요.','Some tasks or evidence need review. Review them and generate a new report.');
      else{allowed=true;status.textContent=reportText('승인 조건 확인 완료. 위 개정의 PDF를 확인한 뒤 승인을 확정하세요.','Approval requirements checked. Review this revision’s PDF before confirming approval.');}
    }catch(e){if(d.el.isConnected)alert.textContent=e.message;}
    if(d.el.isConnected)button.disabled=!allowed;
  }
  function reportJobs(){
    let host=$('#report-jobs');if(!host){host=document.createElement('section');host.id='report-jobs';host.className='report-jobs';const anchor=$('#report-state');(anchor.closest('.report-toolbar')||anchor).after(host)}
    const relevant=reports.filter(r=>(!r.schedule_id||r.schedule_id===activeSchedule)&&!r.withdrawn&&r.period_start<=weekStart(reportWeekCount())),groups=new Map();
    for(let n=1;n<=reportWeekCount();n++){const date=weekStart(n);groups.set(date,{week:n,date,rows:[]})}
    for(const row of relevant){if(!row.period_start)continue;if(!groups.has(row.period_start)){const n=(Date.parse(row.period_start)-Date.parse(activeOrigin))/(7*day)+1;groups.set(row.period_start,{week:Number.isInteger(n)&&n>0?n:null,date:row.period_start,rows:[]})}groups.get(row.period_start).rows.push(row)}
    const stateLabel=r=>r.report_file_id?(r.status==='failed'?reportText('본사 반려','Rejected'):r.status==='approved'?(r.stale?reportText('본사 승인 완료 · 이후 자료 변경','Approved · data changed since approval'):reportText('본사 승인 완료','Approved')):r.stale?reportText('자료 변경 · 재생성 필요','Data changed · regenerate'):r.mode==='draft'?reportText('초안 PDF 생성 완료','Draft PDF ready'):r.mode==='final'?reportText('PDF 생성 완료 · 본사 승인 대기','PDF ready · awaiting approval'):reportText('PDF 생성 완료','PDF ready')):r.status==='failed'?reportText('생성 실패','Generation failed'):r.generation_state==='processing'?reportText('보고서 워커 처리 중','Processing'):reportText('보고서 생성 대기','Queued');
    const actions=r=>r?.report_file_id&&['hq','field'].includes(site.role)?'<div class="report-job-actions"><button type="button" class="secondary" data-report-open="'+esc(r.id)+'">'+reportText('PDF 열기','Open PDF')+'</button><button type="button" class="secondary" data-report-download="'+esc(r.id)+'">'+reportText('PDF 다운로드','Download PDF')+'</button>'+reportDecisionActions(r)+'</div>':'';
    const item=r=>'<div class="report-history-row"><div class="report-job-info"><span>'+esc(r.mode==='final'?reportText('최종본','Final'):reportText('초안','Draft'))+' · '+reportText('개정','Revision')+' '+esc(r.revision)+'</span><small>'+esc(r.generated_at?stamp(r.generated_at):'—')+'</small><strong>'+esc(stateLabel(r))+'</strong>'+reportDecisionNote(r)+'</div>'+actions(r)+'</div>';
    host.innerHTML='<div class="report-week-heading"><div><h3>'+reportText('주차별 보고서','Weekly reports')+'</h3><p>'+reportText('주차별 최신 PDF와 개정 이력을 확인하세요.','Find the latest PDF and revision history by week.')+'</p></div><div class="report-week-controls"><button type="button" class="secondary" id="toggle-reports" aria-controls="report-week-grid" aria-expanded="'+!reportListCollapsed+'">'+(reportListCollapsed?reportText('목록 펼치기','Expand list'):reportText('목록 접기','Collapse list'))+'</button><button class="secondary" id="refresh-reports">'+reportText('상태 새로고침','Refresh status')+'</button></div></div><div class="report-week-grid" id="report-week-grid"'+(reportListCollapsed?' hidden':'')+'> '+[...groups.values()].sort((a,b)=>a.date.localeCompare(b.date)).map(group=>{
      const rows=group.rows.sort((a,b)=>b.revision-a.revision),latest=rows[0],file=rows.find(r=>r.report_file_id),end=iso(Date.parse(group.date)+6*day),title=group.week?(reportText('제','Week ')+group.week+reportText('주','')):reportText('기간','Period');
      return '<article class="report-week-card'+(group.date===start()?' is-selected':'')+'"><div class="report-week-card-head"><strong>'+esc(title)+'</strong>'+(group.week?'<button type="button" class="report-week-select" data-report-week="'+group.week+'" '+(creating?'disabled':'')+'>'+reportText('미리보기','Preview')+' →</button>':'')+'</div><small>'+esc(group.date)+' – '+esc(end)+'</small>'+(latest?'<p class="report-week-status">'+esc(stateLabel(latest))+'</p>'+reportDecisionNote(latest)+(file&&file.id!==latest.id?'<p class="report-week-note">'+reportText('아래 파일은 이전 개정입니다.','The available PDF is an earlier revision.')+'</p>':'')+actions(file)+(site.role==='hq'&&group.week&&latest.stale&&latest.report_file_id&&['draft','final'].includes(latest.mode)?'<button type="button" class="secondary" data-report-regenerate="'+esc(group.date)+'" '+(creating?'disabled':'')+'>'+reportText('이 주차 보고서 다시 만들기','Regenerate this week’s report')+'</button>':'')+'<button type="button" class="secondary" data-report-history="'+esc(group.date)+'" aria-haspopup="dialog">'+reportText('개정 이력','Revision history')+' '+rows.length+reportText('건','')+'</button>':'<p class="report-week-empty">'+reportText('생성된 보고서 없음','No report generated')+'</p>')+'</article>';
    }).join('')+'</div>';
    if(reportPollTimer){clearTimeout(reportPollTimer);reportPollTimer=null}
    if(relevant.some(r=>r.status==='pending'&&!r.report_file_id)&&!creating){const g=generation;reportPollTimer=setTimeout(async()=>{reportPollTimer=null;if(g!==generation||document.visibilityState==='hidden')return;try{api.invalidate();reports=(await allReports(site.code,activeSchedule)).items;if(g===generation)renderReport()}catch(e){state(e.message,true)}},5000)}
    $('#toggle-reports').onclick=()=>{reportListCollapsed=!reportListCollapsed;$('#report-week-grid').hidden=reportListCollapsed;const toggle=$('#toggle-reports');toggle.setAttribute('aria-expanded',String(!reportListCollapsed));toggle.textContent=reportListCollapsed?reportText('목록 펼치기','Expand list'):reportText('목록 접기','Collapse list')};
    $('#refresh-reports').onclick=async()=>{api.invalidate();await load()};
    host.querySelectorAll('[data-report-week]').forEach(b=>b.onclick=()=>changeWeek(b.dataset.reportWeek));
    host.querySelectorAll('[data-report-regenerate]').forEach(button=>button.onclick=async()=>{
      const group=groups.get(button.dataset.reportRegenerate),row=group?.rows?.[0];
      if(creating||site.role!=='hq'||!group?.week||!row?.stale||!row.report_file_id||!['draft','final'].includes(row.mode))return;
      button.disabled=true;
      try{await createReport(row.mode,{code:site.code,schedule:activeSchedule,week:group.week,periodStart:group.date})}
      finally{if(button.isConnected)button.disabled=false}
    });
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
  async function createReport(mode,target=null){
    if(creating||!material||site.role!=='hq'||!['draft','final'].includes(mode))return;
    const code=site.code,schedule=activeSchedule;
    if(target&&(target.code!==code||target.schedule!==schedule||!Number.isInteger(target.week)||target.week<1||weekStart(target.week)!==target.periodStart))return;
    const reportStart=target?.periodStart||start(),g=generation;
    creating=true;$('#report-week').disabled=true;$('#create-report').disabled=true;$('#create-final').disabled=true;$('#report-state').textContent='보고서 생성 요청 중…';
    api.invalidate?.();
    try{
      if(target&&mode==='final'){
        const input=await api.reportInput(code,schedule,reportStart,'latest_approved');
        if(g!==generation||site.code!==code||activeSchedule!==schedule)return;
        if(!input.ready_for_final){
          const missing=(input.readiness?.tasks||[]).filter(t=>!t.has_data).map(t=>t.task_name||t.task_id);
          const dates=input.readiness?.missing_daily_dates||[],reasons=[];
          if(!input.tasks?.length)reasons.push(reportText('해당 주차 작업 없음','No tasks for this week'));
          if(input.readiness?.vision?.complete===false)reasons.push(reportText('비전 결과 전달 미완료','Vision delivery incomplete'));
          if(missing.length)reasons.push(reportText('작업 자료 부족: ','Missing task evidence: ')+missing.slice(0,5).join(', ')+(missing.length>5?' …':''));
          if(dates.length)reasons.push(reportText('일일 사진 부족: ','Missing daily photos: ')+dates.join(', '));
          throw Error(reportText('최종 보고서를 만들 수 없습니다. ','Cannot generate a final report. ')+(reasons.join(' · ')||reportText('필수 사진·작업 자료를 확인하세요.','Check required photos and task evidence.')));
        }
      }
      const job=await api.createReport(code,schedule,{id:crypto.randomUUID(),week_start:reportStart,mode,schedule_basis:'latest_approved'});const deadline=Date.now()+120000;let finished=false;while(Date.now()<deadline){await new Promise(resolve=>setTimeout(resolve,3000));if(site.code!==code||activeSchedule!==schedule)return;$('#report-state').textContent='보고서 워커 처리 중…';api.invalidate?.();const result=await api.reports(code,schedule),row=result.items.find(x=>x.id===job.id);if(row?.status==='failed')throw Error('보고서 생성에 실패했습니다. 작업 기록을 확인하세요.');if(row?.report_file_id){finished=true;break}}api.invalidate?.();await load();if(!finished)$('#report-state').textContent='보고서 생성 요청이 접수되었습니다. 아직 처리 중이므로 잠시 후 새로고침하세요.'}catch(e){$('#report-state').textContent=e.message;error(e)}finally{creating=false;$('#report-week').disabled=false;$('#create-report').disabled=false;$('#create-final').disabled=!material?.ready_for_final}
  }
  function updateLocalizedSiteNames(){
    const entries=catalogue(),byId=new Map(entries.map(s=>[s.id,s]));
    document.querySelectorAll('[data-live-site]').forEach(link=>{
      const entry=byId.get(link.dataset.liveSite),label=link.querySelector('.site-name');
      if(!entry||!label)return;
      const text=Array.from(label.childNodes).find(node=>node.nodeType===3);
      if(text)text.nodeValue=entry.name;else label.prepend(document.createTextNode(entry.name));
    });
    document.querySelectorAll('.closed-site-links [data-site-name-id]').forEach(link=>{
      const entry=byId.get(link.dataset.siteNameId);if(entry)link.textContent=entry.name;
    });
    if(page!=='home')return;
    const selected=byId.get(chosenSite),label=document.querySelector('#selected-name');
    if(selected&&label)label.textContent=selected.name;
    const heading=document.querySelector('.summary-heading h2');
    if(selected&&heading){
      const en=window.AlohaI18n?.locale?.().startsWith('en');
      const archive=chosenSite!=='brea'&&storeScope.sourceOnly;
      const partial=chosenSite!=='brea'&&(!storeScope.ready||!storeScope.connected);
      heading.textContent=selected.name+(archive?(en?' AWS archive':' AWS 보관 자료'):partial?(en?' overview':' 현황'):(en?' overview':' 전체 관리'));
    }
    renderMapTotals();
    AWSMap.draw(entries.filter(s=>s.connected&&s.lifecycle_status!=='closed'),chosenSite,selectSite);
  }
  document.addEventListener('aloha:language-changed',()=>{updateLocalizedSiteNames();if(page==='report'&&material)renderReport();if(page==='review'&&selected)detail(selected,$('#detail'))});
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'){preload.cancel();if(reportPollTimer){clearTimeout(reportPollTimer);reportPollTimer=null}if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}return}if(page==='report'&&!creating)reportJobs();const current=all.find(t=>t.id===selected);if(page==='review'&&selected&&current?.processing_route==='ai')detail(selected,$('#detail'))});window.addEventListener('pagehide',()=>{overviewStopped=true;if(overviewTimer)clearInterval(overviewTimer);reviewRefreshStopped=true;if(reviewRefreshTimer)clearInterval(reviewRefreshTimer);preload.cancel();if(reportPollTimer)clearTimeout(reportPollTimer);if(detailPollTimer){clearTimeout(detailPollTimer);detailPollTimer=null}closePhoto?.();photos?.dispose()});
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  let router=null,mountedURL=location.href;
  const routeState=()=>({sites,site,activeSchedule,activeOrigin,week,tasks,all,material,requests,reports,dailyItems,dailyError,selected,full,scope,analysisView,filter,reviewRange,reviewLaneFilter,chosenSite,storeScope,loadedWeek,reportListCollapsed});
  function stopRoute(){
    window.AlohaPunchIntegration?.reset();
    generation++;detailGeneration++;storeGeneration++;pendingStore=null;homeRendered=null;chatReady=false;overviewStopped=true;reviewRefreshStopped=true;
    for(const id of [overviewTimer,reviewRefreshTimer])clearInterval(id);
    for(const id of [detailPollTimer,reportPollTimer])clearTimeout(id);
    overviewTimer=reviewRefreshTimer=detailPollTimer=reportPollTimer=null;
    preload.cancel();noticeCleanup?.();noticeCleanup=null;closePhoto?.();closePhoto=null;resetPhotos();
  }
  function resetRoute(url,snapshot){
    params=new URLSearchParams(url.search);path=url.pathname;explicitScope=params.has('scope');
    page=path.includes('00-site')?'gantt':path.includes('01-hq')?'review':path.includes('03-weekly')?'report':'home';
    requestedSite=params.get('site');requestedWeek=Number(params.get('week'));hasLinkedWeek=Number.isInteger(requestedWeek)&&requestedWeek>=1&&requestedWeek<=52;
    week=hasLinkedWeek?requestedWeek:AWSConnection.week();selected=params.get('task');full=false;scope=['week','completed','pending','all'].includes(params.get('scope'))?params.get('scope'):page==='review'?'pending':'week';
    analysisView='analysis';filter=['schedule','review','done'].includes(params.get('filter'))?params.get('filter'):'all';
    reviewRange=['all','current','custom'].includes(params.get('range'))?params.get('range'):params.get('range')==='week'||scope==='week'?'custom':'all';
    reviewLaneFilter=params.get('lane')==='returned'?'returned':'needs';chosenSite=requestedSite||'brea';
    tasks=[];all=[];material=null;requests=[];reports=[];dailyItems=[];dailyError='';storeScope={ready:false,connected:true};loadedWeek=null;activeSchedule=null;activeOrigin='2025-01-06';
    reportListCollapsed=true;storeViews.clear();homeRendered=null;pendingStore=null;overviewRefreshing=false;reviewRefreshing=false;overviewStopped=false;reviewRefreshStopped=false;
    if(snapshot){({sites,site,activeSchedule,activeOrigin,week,tasks,all,material,requests,reports,dailyItems,dailyError,selected,full,scope,analysisView,filter,reviewRange,reviewLaneFilter,chosenSite,storeScope,loadedWeek,reportListCollapsed}=snapshot.state);}
    document.body.classList.remove('home-screen','gantt-screen','review-screen','site-chat-open');
    document.body.removeAttribute('data-load-error');document.body.removeAttribute('data-fetching');
  }
  function canLeave(){
    if(creating||window.AlohaPunchIntegration?.hasDraft()||document.querySelector('.demo-dialog,dialog[open]')){U.toast('열린 작업을 마친 뒤 이동해 주세요.');return false;}
    return true;
  }
  async function activateRoute({url,template,session:nextSession,snapshot}){
    stopRoute();resetRoute(url,snapshot);
    // Keep the common nodes; only page-specific content is replaced.
    const work=$('.work'),old=Object.fromEntries(['bread','heading','tabs'].map(c=>[c,work.querySelector('.'+c)]));
    const parsed=document.createElement('template');parsed.innerHTML=template.html;
    for(const [name,node] of Object.entries(old)){
      const fresh=parsed.content.querySelector('.'+name);
      if(node&&fresh){node.className=fresh.className;node.innerHTML=fresh.innerHTML;fresh.replaceWith(node);}
    }
    work.dataset.routePending='true';work.setAttribute('aria-busy','true');work.replaceChildren(parsed.content);
    if(!snapshot){
      const shell=AlohaScreenRouter.placeholder(page);
      const anchor=$('.tabs')||$('.heading');anchor.after(shell);
    }
    if(template.inline){let style=document.querySelector('style[data-route-template]');if(!style){style=document.createElement('style');style.dataset.routeTemplate='';document.head.insertBefore(style,document.head.querySelector('link[rel=stylesheet]'));}style.textContent=template.inline;}
    for(const href of template.styles){const absolute=new URL(href,url);if(absolute.origin!==location.origin||!absolute.pathname.startsWith('/fe/'))continue;if(![...document.querySelectorAll('link[rel=stylesheet]')].some(l=>new URL(l.href).pathname===absolute.pathname)){const l=document.createElement('link');l.rel='stylesheet';l.href=absolute.href;document.head.append(l);}}
    mountedURL=url.href;
    await startPage({api,session:nextSession},snapshot?.state);
    if(document.body.hasAttribute('data-load-error'))throw Error('화면을 다시 연결합니다.');
    $('#route-placeholder')?.remove();work.setAttribute('aria-busy','false');
    if(!document.body.hasAttribute('data-load-error'))delete work.dataset.routePending;
    window.AlohaTimeSettings?.mount();
    if(snapshot){for(const [selector,top,left] of snapshot.scroll){const el=$(selector);if(el){el.scrollTop=top;el.scrollLeft=left;}}window.scrollTo(snapshot.x,snapshot.y);}else window.scrollTo(0,0);
    if(url.hash)document.getElementById(decodeURIComponent(url.hash.slice(1)))?.scrollIntoView();
  }
  function installRouter(){
    $('#route-placeholder')?.remove();$('.work')?.setAttribute('aria-busy','false');
    if(!document.body.hasAttribute('data-load-error')&&$('.work'))delete $('.work').dataset.routePending;
    if(router||session?.role!=='hq'||document.body.dataset.ready!=='true'||!window.AlohaScreenRouter)return;
    mountedURL=location.href;
    router=AlohaScreenRouter.create({api,session,canLeave,currentURL:()=>mountedURL,
      capture:()=>({state:routeState(),x:scrollX,y:scrollY,scroll:['#task-list','#detail','.gantt-scroll','#chart'].filter(s=>$(s)).map(s=>[s,$(s).scrollTop,$(s).scrollLeft])}),
      activate:activateRoute,destroy:stopRoute,onError:error,
      onReady:()=>{},
      prefetchData:()=>{if(!chatReady||creating||pendingStore||document.hidden)return;const c=page==='home'&&chosenSite!=='brea'?storeScope:null,code=c?.site?.code||site?.code,schedule=c?c.schedule:activeSchedule,date=c?c.start:start();if(!code||!schedule||!date||c&&!c.ready)return;Promise.allSettled([api.tasks(code,schedule),api.reportInput(code,schedule,date,'latest_approved'),api.reports(code,schedule)]);}
    });
    router.prefetch();
  }
  // Query-only controls update their URL without remounting the current view.
  for(const event of ['focus','visibilitychange']){
    (event==='focus'?window:document).addEventListener(event,()=>{refreshOverview();refreshReview()});
  }
  document.addEventListener('aloha:route-state',()=>{mountedURL=location.href;});
  startPage().then(installRouter);
})();

