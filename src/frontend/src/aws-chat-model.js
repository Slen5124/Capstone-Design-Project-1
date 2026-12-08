/* Read-only project answers from the authorized API. No demo data or mutations. */
((root) => {
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const labels={planned:'자료 대기',ai_observing:'AI 관측 대기',field_confirmation_required:'현장 확인 필요',rejected:'반려 · 재제출 필요',confirmed:'완료 확인',accepted:'진행 보고 수락',review_pending:'증빙 검토 대기',completion_requested:'완료 확인 요청',observation_review_pending:'AI 관측 검토 대기',ai_observation_accepted:'AI 관측 수락'};
  const requestLabels={pending:'검토 대기',accepted:'승인 · 일정 적용 전',approved:'승인 · 일정 적용 전',applied:'승인 · 일정 적용 완료',rejected:'반려'};
  const day=86400000,addDays=(date,n)=>new Date(Date.parse(date)+n*day).toISOString().slice(0,10);
  const number=v=>v!==null&&v!==undefined&&v!==''&&Number.isFinite(Number(v));
  const percent=(v,scale=1)=>number(v)&&Number(v)>=0&&Number(v)*scale<=100?Number((Number(v)*scale).toFixed(2))+'%':null;
  function localDate(value,ctx){
    if(/^\d{4}-\d{2}-\d{2}$/.test(value))return value;
    try{const parts=new Intl.DateTimeFormat('en-CA',{timeZone:ctx.site.timezone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(value));return ['year','month','day'].map(type=>parts.find(p=>p.type===type).value).join('-');}catch{return '날짜 확인 필요';}
  }
  const taskLink=(ctx,t,week=ctx.week)=>{
    const q=new URLSearchParams({mode:ctx.mode||'aws',week:String(week),task:t.id});
    return (ctx.role==='field'?'02-field-submission.html':'01-hq-review.html')+'?'+q;
  };
  const link=(ctx,t,week)=>'<a href="'+esc(taskLink(ctx,t,week))+'">'+esc(t.task_name)+' · ID '+esc(t.source_task_id??'—')+' ↗</a>';
  function progress(t,ctx){
    const rows=[];
    for(const o of t.observations||[]){
      const value=o.status==='observed'?percent(o.installed_ratio,100):null;
      const old=o.observation_date&&o.observation_date<ctx.start?' · 이전 관측':'';
      rows.push('AI 관측 '+esc([o.target_key,o.view_key].filter(Boolean).join(' / '))+': '+(value||'관측값 없음')+(o.observation_date?' · '+esc(o.observation_date)+old:'')+(o.hold_reason?' · '+esc(o.hold_reason):''));
    }
    const sub=t.latest_submission;
    if(sub){const p=percent(sub.details?.progress_percent),date=sub.details?.captured_at||sub.occurred_at;rows.push('현장 제출: '+(p||'진행률 미등록')+(date?' · '+esc(localDate(date,ctx)):''));}
    return rows.join('<br>')||'등록된 관측값·현장 제출이 없습니다.';
  }
  function taskRows(tasks,ctx,week=ctx.week){return tasks.map(t=>'<p>'+link(ctx,t,week)+'<br>'+esc(labels[t.status]||t.status||'상태 미등록')+'<br>계획 '+esc(t.planned_start)+' — '+esc(t.planned_finish)+'<br>'+progress(t,ctx)+(t.status==='rejected'&&t.latest_review?.body?'<br>반려 사유: '+esc(t.latest_review.body):'')+'</p>').join('');}
  function matching(question,tasks){
    const q=question.toLowerCase(),id=q.match(/\bid\s*[:#]?\s*(\d+)\b/i);
    if(id)return tasks.filter(t=>String(t.source_task_id)===id[1]);
    const surfaces=[[/벽|wall|drywall/i,/wall|벽|drywall/i],[/천장|ceiling/i,/ceiling|천장/i],[/바닥|floor/i,/floor|바닥/i]];
    const requested=surfaces.filter(([re])=>re.test(q));
    if(requested.length)return tasks.filter(t=>requested.some(([,re])=>re.test([t.task_name,t.surface_type,...(t.observations||[]).map(o=>o.target_key)].join(' '))));
    return tasks.filter(t=>t.task_name&&q.includes(t.task_name.toLowerCase()));
  }
  function intent(q){
    if(/다음|차주|next week/i.test(q))return 'next';
    if(/기간|연장|지연|이월|변경|extension|delay/i.test(q))return 'changes';
    if(/공정|벽|바닥|천장|분석|관측|진행률|퍼센트|선택|이 작업|\bid\s*\d|wall|floor|ceiling|progress|\bAI\b/i.test(q))return 'progress';
    if(/검토|확인|이번|보고|사진|작업|review|this week/i.test(q))return 'summary';
    return 'help';
  }
  async function answer(ctx,question){
    if(ctx?.connected===false)return {html:'선택한 매장의 자료가 아직 연결되지 않았습니다. 연결된 매장을 선택해 주세요.'};
    if(!ctx?.api||!ctx.site?.code||!ctx.schedule||!ctx.start||!ctx.ready)return {html:'현장 자료를 불러오는 중이거나 연결을 확인할 수 없습니다. 화면의 연결 상태를 확인한 뒤 다시 질문해 주세요.'};
    let type=intent(question);
    if(/승인해|반려해|제출해|삭제해|변경해|생성해|만들어/.test(question))return {html:'여기서는 저장된 자료를 조회합니다. 제출·승인·변경·보고서 생성은 해당 화면의 버튼을 이용해 주세요.'};
    if(type==='changes'){
      const {items=[]}=await ctx.api.changeRequests(ctx.site.code,ctx.schedule);
      return {html:'<strong>공정표 전체 변경 요청 '+items.length+'건</strong><br>승인 여부와 실제 일정 적용 상태를 구분합니다.'+(items.map(r=>'<p>'+link(ctx,{id:r.task_id,task_name:r.task_name,source_task_id:r.source_task_id})+'<br>'+esc(requestLabels[r.status]||r.status)+'<br>요청 종료일: '+esc(r.proposed_finish||'변경 없음')+'<br>'+esc(r.reason||'')+'</p>').join('')||'<p>등록된 변경 요청이 없습니다.</p>')};
    }
    const next=type==='next',start=next?addDays(ctx.start,7):ctx.start,week=ctx.week+(next?1:0);
    const {items:tasks=[]}=await ctx.api.tasks(ctx.site.code,ctx.schedule,start);
    const scoped={...ctx,start,week};
    if(next)return {html:'<strong>제'+week+'주 예정 작업 '+tasks.length+'건</strong><br>'+esc(start)+' — '+esc(addDays(start,6))+(taskRows(tasks,scoped,week)||'<p>이 기간과 겹치는 공정표 작업이 없습니다.</p>')};
    const matched=matching(question,tasks);
    if(type==='help'&&!matched.length)return {html:'현재 매장의 일정과 저장된 자료를 확인할 수 있습니다.<br><br>“이번 주 검토할 작업”, “추가 기간 요청”, “다음 주 할 일”, “벽·천장·바닥 진행률”, 작업 이름이나 “ID 45 진행률”을 물어보세요.'};
    if(type==='progress'||matched.length){
      const specific=/벽|바닥|천장|wall|floor|ceiling|\bid\s*[:#]?\s*\d/i.test(question);
      const chosen=/선택|이 작업/.test(question)?tasks.filter(t=>t.id===ctx.selected):matched.length||specific?matched:tasks;
      return {html:'<strong>제'+ctx.week+'주 작업별 관측·제출 자료</strong>'+ (taskRows(chosen,ctx)||'<p>해당 주차에 일치하는 작업이 없습니다. 간트 작업명이나 ID로 질문해 주세요.</p>')+'<p>AI 관측과 현장 제출 수치는 출처가 다르며, 100% 보고와 본사 완료 확인은 별도입니다.</p>'};
    }
    const waiting=tasks.filter(t=>['completion_requested','review_pending','observation_review_pending'].includes(t.status));
    return {html:'<strong>제'+ctx.week+'주 작업 '+tasks.length+'건 · 본사 검토 대기 '+waiting.length+'건</strong>'+ (taskRows(tasks,ctx)||'<p>이 기간과 겹치는 공정표 작업이 없습니다.</p>')};
  }
  const model={answer,intent,matching,progress,taskLink};
  if(typeof module!=='undefined')module.exports=model;else root.AWSChatModel=model;
})(typeof window==='undefined'?globalThis:window);
