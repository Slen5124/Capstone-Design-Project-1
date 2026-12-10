/* Read-only, task-scoped AI evidence for the field workspace. */
((root)=>{
  const photos=typeof require==='function'?require('./daily-photo.js'):root.AWSDailyPhoto;
  const day=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value+'T00:00:00Z'))&&new Date(value+'T00:00:00Z').toISOString().slice(0,10)===value?value:'';
  const shift=(value,days)=>new Date(Date.parse(value+'T00:00:00Z')+days*86400000).toISOString().slice(0,10);
  const fraction=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=1;
  function range(task,home){
    const start=day(task.actual_start||task.effective_start||task.planned_start)||day(home.period_start);
    const ends=[home.period_finish,task.ai_review?.progress_reference_date,task.ai_review?.monitoring?.state==='awaiting_hq'?task.ai_review.monitoring.stopped_on:null].map(day).filter(Boolean).sort();
    return {start,end:ends[0]||''};
  }
  function measurements(task,item){
    const values=item.surface_measurements||[],surfaces=Array.isArray(values)?values:Object.entries(values).map(([surface,m])=>({...m,surface}));
    const surface=surfaces.find(m=>(m.surface||m.surface_key)===task.surface_type||m.surface_key==='surface.'+task.surface_type);
    const valid=m=>m&&m.held!==true&&!['held','unsupported','failed'].includes(m.status)&&fraction(m.effective_installed_fraction);
    if(surface)return valid(surface)?[{label:task.surface_type,fraction:surface.effective_installed_fraction,scope:'surface'}]:[];
    return (item.comparison_measurements||[]).filter(m=>m.surface_type===task.surface_type&&m.target_key&&valid(m))
      .map(m=>({label:m.target_key,fraction:m.effective_installed_fraction,scope:'roi'}));
  }
  function latest(task,items,{start,end}){
    if(!day(start)||!day(end)||end<start||!['wall','ceiling','floor'].includes(task.surface_type))return null;
    const rows=(items||[]).filter(item=>day(item.observation_date)&&item.observation_date>=start&&item.observation_date<=end&&
      item.selected_candidate_is_official===true&&item.display_phase==='official'&&!photos.rejected(item)&&
      !item.comparison_only&&!item.pre_task_comparison&&!item.comparison_unavailable_reason&&photos.photoId(item)&&measurements(task,item).length);
    rows.sort((a,b)=>a.observation_date.localeCompare(b.observation_date)||String(a.captured_at||'').localeCompare(String(b.captured_at||''))||String(a.daily_record_id||'').localeCompare(String(b.daily_record_id||'')));
    const item=rows.at(-1);
    return item?{date:item.observation_date,capturedAt:item.captured_at,analyzedAt:item.analyzed_at,photoId:photos.photoId(item),reviewState:item.review_state,measurements:measurements(task,item)}:null;
  }
  async function load(api,code,schedule,task,home,{active=()=>true}={}){
    const context=range(task,home);
    if(!day(context.start)||!day(context.end)||context.end<context.start||!active())return null;
    for(let end=context.end;end>=context.start;){
      const start=shift(end,-30)<context.start?context.start:shift(end,-30),items=[];
      let offset=0;
      while(active()){
        const page=await api.dailyRecords(code,{schedule_id:schedule,task_id:task.id,date_from:start,date_to:end,include_comparison:true,limit:100,offset});
        if(!active())return null;
        if(!Array.isArray(page.items)||!Number.isSafeInteger(page.total)||page.total<0||!page.items.length&&offset<page.total)throw Error('AI evidence page incomplete');
        items.push(...page.items);offset+=page.items.length;
        if(offset>=page.total)break;
      }
      if(!active())return null;
      const selected=latest(task,items,context);if(selected)return selected;
      end=shift(start,-1);
    }
    return null;
  }
  function markup(model,esc,formatDate){
    if(!model)return '<p class="field-note">이 조회 주차까지 유효한 AI 관측 사진이 없습니다.</p>';
    const text=ko=>esc(ko);
    const percent=model.measurements.map(m=>'<div><dt>'+text(m.scope==='roi'?'선택 영역 설치율':'표면 설치율',m.scope==='roi'?'ROI installed':'Surface installed')+(m.scope==='roi'?' <span class="field-ai-target">'+esc(m.label)+'</span>':'')+'</dt><dd>'+(m.fraction*100).toFixed(2)+'%</dd></div>').join('');
    return '<h3>'+text('최신 AI 관측 사진','Latest AI observation photo')+'</h3><p class="field-ai-day">'+esc(model.date.replaceAll('-','.'))+'</p>'+
      '<button type="button" class="field-evidence-open field-ai-photo" data-evidence-file="'+esc(model.photoId)+'" aria-label="AI 관측 원본 사진 크게 보기"><img data-evidence-thumb="'+esc(model.photoId)+'" alt="AI 관측 원본 사진"><span class="field-evidence-status">미리보기 불러오는 중…</span></button>'+
      '<dl class="field-ai-values">'+percent+'<div><dt>'+text('촬영 일시','Captured')+'</dt><dd>'+esc(model.capturedAt?formatDate(model.capturedAt):'—')+'</dd></div><div><dt>'+text('분석 일시','Analyzed')+'</dt><dd>'+esc(model.analyzedAt?formatDate(model.analyzedAt):'—')+'</dd></div><div><dt>'+text('사진 판정','Evidence validity')+'</dt><dd>'+text(model.reviewState==='auto_valid'?'자동 유효':'유효 관측',model.reviewState==='auto_valid'?'Automatically valid':'Valid observation')+'</dd></div></dl>'+
      '<p class="field-note">'+text('사진 속 표면의 설치 비율이며 작업 전체 진행률이나 본사 완료 승인을 뜻하지 않습니다.','This measures the installed surface in the photo, not overall task progress or HQ completion approval.')+'</p>';
  }
  const api={range,latest,load,markup};
  if(typeof module!=='undefined')module.exports=api;else root.FieldAI=api;
})(typeof window==='undefined'?globalThis:window);
