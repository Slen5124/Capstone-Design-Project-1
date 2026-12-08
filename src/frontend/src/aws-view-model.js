/* Presentation rules only; all evidence, decisions and dates come from the API. */
((root)=>{
 const groups=[
  {key:'schedule',label:'일정·계획',hint:'계획 작업 · 일정 확인'},
  {key:'review',label:'확인·보완',hint:'완료 요청 · AI 관측 · 증빙 검토 · 변경 요청 · 반려'},
  {key:'done',label:'처리 완료',hint:'완료 확인 · 관측 결과 수락 · 검토 수락'}
 ];
 const labels={planned:'계획 작업',ai_observing:'AI 관측 대기',field_confirmation_required:'현장 확인 필요',rejected:'반려',confirmed:'완료 확인',accepted:'검토 수락',review_pending:'증빙 검토 대기',completion_requested:'완료 확인 요청',observation_review_pending:'AI 관측 검토',ai_observation_accepted:'관측 결과 수락'};
 const pendingRequest=(t,requests=[])=>t.id!=null&&Array.isArray(requests)?requests.find(r=>r.task_id===t.id&&r.status==='pending'):undefined;
 function group(t,requests=[]){return pendingRequest(t,requests)?'review':['confirmed','accepted','ai_observation_accepted'].includes(t.status)?'done':['rejected','field_confirmation_required','review_pending','completion_requested','observation_review_pending'].includes(t.status)?'review':'schedule'}
 function reviewLane(t,requests=[]){return group(t,requests)!=='review'?null:t.status==='rejected'&&!pendingRequest(t,requests)?'returned':'needs'}
 function status(t,requests=[]){
  const request=pendingRequest(t,requests);if(request)return request.request_type==='work'?'작업 변경 요청':request.request_type==='schedule'?'일정 변경 요청':'추가 기간 요청';
  return labels[t.status]||t.status;
 }
 function statusLabels(t,requests=[]){
  const changes=new Set(t.id!=null&&Array.isArray(requests)?requests.filter(r=>r.task_id===t.id&&r.status==='pending').map(r=>status(t,[r])):[]);
  return [...new Set([labels[t.status]||t.status,...['추가 기간 요청','일정 변경 요청','작업 변경 요청'].filter(label=>changes.has(label)),...(resubmission(t)?['완료 후 재보고']:[])].filter(Boolean))];
 }
 function taskWeekRange(task,origin){
  const day=value=>{
   if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
   const parsed=new Date(value+'T00:00:00Z');
   return Number.isFinite(+parsed)&&parsed.toISOString().slice(0,10)===value?+parsed:null;
  };
  const first=day(task?.planned_start),last=day(task?.planned_finish),base=day(origin);
  if(first===null||last===null||base===null||first<base||last<first)return '';
  const start=Math.floor((first-base)/604800000)+1,finish=Math.floor((last-base)/604800000)+1;
  return 'W'+start+(start===finish?'':'–W'+finish);
 }
 function source(t){
  const handoff=Array.isArray(t.handoffs)&&t.handoffs.length>0;
  const ids=t.latest_submission?.details?.field_handoff_ids;
  const fieldProof=Array.isArray(ids)&&ids.length>0&&['review_pending','completion_requested','accepted','confirmed','rejected','field_confirmation_required'].includes(t.status);
  const resubmitted=!!t.latest_submission?.details?.submission_confirmation?.completion_event_id;
  return t.processing_route==='ai'&&!handoff&&!fieldProof&&!resubmitted?'ai':'field';
 }
 function resubmission(t){
  if(t.submission_context?.is_reopened!==true)return null;
  const proof=t.latest_submission?.details||{},confirmation=proof.submission_confirmation||{};
  return {completed_at:t.submission_context.completed_at,previous_progress_percent:confirmation.previous_progress_percent,
    progress_percent:proof.progress_percent,progress_decrease:confirmation.progress_decrease===true};
 }
 function baseline(task,events,request){
  let start=task.start,finish=task.finish;
  const applied=events.filter(e=>e.event_type==='schedule_apply'&&e.request_id===request.id).at(-1);
  if(applied?.details?.before_finish)return {start:applied.details.before_start,finish:applied.details.before_finish};
  for(const e of events.filter(e=>e.event_type==='schedule_apply'&&e.occurred_at<request.created_at).sort((a,b)=>a.occurred_at.localeCompare(b.occurred_at))){
   start=e.details?.after_start||null;finish=e.details?.after_finish||null;
  }
  return {start,finish};
 }
 function timelineRows(items=[],limit=5){
  if(!Array.isArray(items))return [];
  const byId=new Map(items.map(event=>[String(event.id),event]));
  const instant=value=>Number.isFinite(Date.parse(value||''))?Date.parse(value):null;
  const fixture=event=>event?.details?.is_demo===true||typeof event?.details?.fixture_batch==='string'&&!!event.details.fixture_batch.trim();
  const attempt=event=>Number.isInteger(event?.details?.attempt)&&event.details.attempt>0?event.details.attempt:null;
  const rows=items.map(event=>{
   const target=byId.get(String(event.target_event_id)),details=event.details||{},snapshot=details.kind==='weekly_snapshot';
   let display_at=event.occurred_at,demo_time=false;
   const anchor=['submission','resubmission'].includes(event.event_type)?event:target;
   const captured=instant(anchor?.details?.captured_at),recorded=instant(event.occurred_at);
   if(fixture(event)&&captured!==null&&recorded!==null&&Math.abs(recorded-captured)>86400000){
    const review=['review_accept','review_reject','completion_confirm'].includes(event.event_type);
    const sequenceGap=Math.min(4,Math.max(1,Number(details.sequence||0)-Number(anchor?.details?.sequence||0)));
    display_at=new Date(captured+(review?(30+sequenceGap*15)*60000:0)).toISOString();demo_time=true;
   }
   const number=attempt(event),targetAttempt=attempt(target);
   let label=snapshot?'주간 진행 기록':event.event_type==='submission'&&number?number+'차 제출':event.event_type==='resubmission'&&number?number+'차 재제출':null;
   const reviewLabel={review_accept:'본사 수락',review_reject:'본사 반려',completion_confirm:'본사 완료 확인'}[event.event_type];
   if(reviewLabel)label=reviewLabel+(targetAttempt?' · '+targetAttempt+'차':'');
   return {event,label,display_at,recorded_at:event.occurred_at,demo_time};
  }).sort((a,b)=>(instant(a.display_at)??-Infinity)-(instant(b.display_at)??-Infinity)||Number(a.event.details?.sequence||0)-Number(b.event.details?.sequence||0)||String(a.event.id).localeCompare(String(b.event.id)));
  const numbered=rows.map((row,index)=>({...row,position:index+1}));
  return Number.isInteger(limit)&&limit>0?numbered.slice(-limit):[];
 }
 function reportDailyPhoto(material,date){
  const original=(material.daily_site_photos||[]).find(row=>row.date===date&&!row.is_demo);
  if(original)return original;
  return (material.daily_demo_photos||[]).find(row=>{
   const p=row.photo_provenance,a=material.asset_manifest?.[row.file_id];
   return row.date===date&&row.is_demo===true&&row.source==='ai_generated_demo'&&row.analysis_status==='not_run'&&
    p?.kind==='ai_generated_demo'&&p.site_code===material.site_code&&p.schedule_id===material.schedule_id&&
    p.file_id===row.file_id&&/^[a-f0-9]{64}$/.test(p.manifest_sha256||'')&&a?.kind==='photo'&&a.sha256===p.source_sha256;
  });
 }
 function reportEvidence(task){
  return {photos:(task.photos||[]).filter(p=>p.report_eligible!==false).length,
   analyses:(task.analyses||[]).length,reviewed:task.review_complete===true,
   supplement:task.requires_manager_evidence===true};
 }
 function reportTaskRoute(task,requests=[]){
  return {range:'all',scope:'all',filter:group(task,requests),lane:reviewLane(task,requests)||'all'};
 }
 const value={groups,labels,group,status,statusLabels,taskWeekRange,source,baseline,reviewLane,timelineRows,reportDailyPhoto,reportEvidence,reportTaskRoute,resubmission};
 if(typeof module!=='undefined')module.exports=value;else root.AWSView=value;
})(typeof window==='undefined'?globalThis:window);
