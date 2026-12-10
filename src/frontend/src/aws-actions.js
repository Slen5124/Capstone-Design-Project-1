/* Original request-card/thread presentation backed exclusively by scoped APIs. */
window.AWSActions=({api,session,site,refresh,onError,getTasks,week=()=>7,actor='hq'})=>{
 const U=window.DemoUI,esc=window.ALOHA.esc;
 const text=(ko,en)=>window.AlohaI18n?.locale?.()?.startsWith('en')?en:ko;
 const role=actor==='hq'&&site.role==='hq'?'hq':actor==='field'&&site.role==='field'?'field':'viewer';
 const stages=r=>window.AlohaGanttWorkflows?.approvalHTML?.(r.workflow)||'';
 const requestStatus=r=>window.AlohaGanttWorkflows?.approvalLabel?.(r.workflow)||statusLabel(r.status);
 const title=site.code==='brea-weekly-test-20261109'?'브레아 매장':site.name;
 const statusLabel=s=>({pending:'검토 대기',accepted:'수락 · 적용 대기',applied:'수락 · 적용 완료',rejected:'반려'}[s]||s);
 const kind=s=>({extension:'일정 변경 · 추가 기간 요청',schedule:'일정 변경 요청',work:'작업 변경 요청'}[s]||s);
 const date=d=>d?esc(String(d).replaceAll('-','.')):'기록 없음';
 const stamp=d=>d?esc(new Intl.DateTimeFormat('ko-KR',{timeZone:site.timezone,dateStyle:'short',timeStyle:'short'}).format(new Date(d))):'시각 미기록';
 const taskRows=async()=>getTasks?getTasks():(await api.tasks(site.code,session.schedule_id)).items;
 let ganttWorkflows;
 const workflows=()=>ganttWorkflows||=(window.AlohaGanttWorkflows?.create({api,session,site,refresh,onError,actor}));
 const eventLabel=s=>({message:'대화',request_accept:'요청 수락',request_reject:'요청 반려',schedule_apply:'일정 반영',work_apply:'작업 변경 반영'}[s]||s);
 const eventTitle=event=>event.details?.kind==='plan_confirmation'?(event.details.role==='field'?(event.details.state==='ok'?text('현장 변경 내용 확인','Site confirmed changes'):text('현장 보완 요청','Site requested changes')):text('중앙 변경 승인','HQ approved changes')):event.details?.kind==='change_proposal_revised'?text('수정안 전달 · 재확인 요청','Revised proposal · confirmation requested'):eventLabel(event.event_type);
 async function attachments(input,cache){
  const files=Array.from(input.files);if(files.length>5)throw Error('첨부는 5개까지 가능합니다.');const ids=[];
  for(const f of files){if(!cache.has(f))cache.set(f,{id:crypto.randomUUID()});const x=cache.get(f);x.result||=await api.upload(site.code,f,{id:x.id,purpose:'attachment'});ids.push(x.result.id)}return ids;
 }
 function classify(t){
  const d=U.dialog('작업 확인 방법','<form class="live-form"><label>작업<strong>'+esc(t.task_name)+'</strong></label><label>확인 방법<select name="route"><option value="field">현장 증빙</option><option value="ai">AI 관측</option><option value="manual_check">직접 확인</option></select></label><label>분류<select name="category">'+['wall','floor','ceiling','fixture','mep','admin','other'].map(v=>'<option>'+v+'</option>').join('')+'</select></label><p role="alert"></p><button class="primary">저장</button></form>');
  const f=d.el.querySelector('form');f.elements.route.value=t.processing_route;f.elements.category.value=t.surface_type||t.category_codes?.[0]||'other';
  f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{const c=f.elements.category.value;await api.classify(site.code,session.schedule_id,t.id,{processing_route:f.elements.route.value,category_codes:[c],surface_type:['wall','floor','ceiling'].includes(c)?c:null});d.close();await refresh()}catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
 }
 async function classifyList(){try{
  const tasks=await taskRows();const d=U.dialog('작업 분류','<div class="classification-list">'+tasks.map(t=>'<button class="secondary" data-classify="'+esc(t.id)+'"><span>ID '+esc(t.source_task_id)+' · '+esc(t.task_name)+'</span><small>'+esc(t.processing_route==='ai'?'AI 관측':t.processing_route==='field'?'현장 증빙':'직접 확인')+'</small></button>').join('')+'</div>',{wide:true});
  d.el.querySelectorAll('[data-classify]').forEach(b=>b.onclick=()=>{d.close();classify(tasks.find(t=>t.id===b.dataset.classify))});
 }catch(e){onError(e)}}
 async function compose(selected,extensionOnly=false){try{
  if(role==='viewer'||extensionOnly&&role!=='field')return;
  const [tasks,orgs]=await Promise.all([extensionOnly&&selected?api.taskDetail(site.code,session.schedule_id,selected.id).then(task=>[task]):taskRows(),api.participants(site.code)]);if(!tasks.length)throw Error('요청할 작업이 없습니다.');if(!orgs.length)throw Error('요청을 받을 회사가 연결되지 않았습니다.');
  const d=U.dialog(extensionOnly?text('추가 기간 요청','Request more time'):'변경 요청 작성','<form id="change-form"><p class="request-log-intro">'+(actor==='hq'?'본사 관리자':'현장 담당자')+'</p><label>요청 대상 작업<select name="task">'+tasks.map(t=>'<option value="'+esc(t.id)+'">ID '+esc(t.source_task_id)+' · '+esc(t.task_name)+'</option>').join('')+'</select></label><div class="current-schedule" id="current-schedule"></div><label>받는 회사<select name="org">'+orgs.map(o=>'<option value="'+esc(o.id)+'">'+esc(o.name)+'</option>').join('')+'</select></label><label>요청 구분<select name="kind"><option value="extension">추가 기간 요청</option><option value="schedule">일정 변경</option><option value="work">작업 변경</option></select></label><div class="proposal-dates"><label>요청 시작일<input type="date" name="start"></label><label>요청 종료일<input type="date" name="finish"></label></div><label id="proposed-work" hidden>변경할 작업 내용<textarea name="work" maxlength="4000"></textarea></label><label>변경 사유<textarea name="reason" maxlength="4000" required></textarea></label><label>관련 파일<input type="file" name="files" multiple></label><small>파일당 10MB · 최대 5개</small><div class="demo-actions"><button class="primary">요청 등록</button></div><p role="alert" class="form-error"></p></form>');
  const f=d.el.querySelector('form'),id=crypto.randomUUID(),cache=new Map();if(selected)f.elements.task.value=selected.id;f.elements.task.disabled=!!(extensionOnly&&selected);f.elements.kind.disabled=extensionOnly;
  const updateDates=()=>{const t=tasks.find(t=>t.id===f.elements.task.value);f.elements.start.value=t.planned_start;f.elements.finish.value=t.planned_finish;d.el.querySelector('#current-schedule').textContent='현재 계획 일정 '+t.planned_start+' ~ '+t.planned_finish;};
  const updateKind=()=>{const work=f.elements.kind.value==='work';d.el.querySelector('.proposal-dates').hidden=work;d.el.querySelector('#proposed-work').hidden=!work;f.elements.work.required=work;f.elements.start.disabled=f.elements.kind.value!=='schedule';f.elements.finish.required=!work;};
  f.elements.task.onchange=updateDates;f.elements.kind.onchange=updateKind;updateDates();updateKind();
  f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{
   const t=tasks.find(t=>t.id===f.elements.task.value),k=extensionOnly?'extension':f.elements.kind.value;
   const r=await api.createChange(site.code,session.schedule_id,t.id,{id,recipient_org_id:f.elements.org.value,request_type:k,expected_start:t.planned_start,expected_finish:t.planned_finish,proposed_start:k==='schedule'?f.elements.start.value:null,proposed_finish:k==='work'?null:f.elements.finish.value,proposed_work:k==='work'?f.elements.work.value:null,reason:f.elements.reason.value,file_ids:await attachments(f.elements.files,cache)});
   d.close();await refresh();await thread(r.id);
  }catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
 }catch(e){onError(e)}}
 async function requestList(){try{
  const data=await api.changeRequests(site.code,session.schedule_id);
  const d=U.dialog(title+' · 변경 요청','<div class="request-log"><p class="request-log-intro">요청을 선택하면 변경 내용과 주고받은 대화, 첨부파일을 확인할 수 있습니다.</p><div class="request-log-toolbar"><strong>'+(actor==='hq'?'본사 관리자':'현장 담당자')+'</strong><div class="demo-actions" style="display:flex;flex-wrap:wrap;gap:8px">'+(role==='hq'?'<button class="primary" id="change-new">+ 변경 요청 작성</button>':'')+(role!=='viewer'?'<button class="secondary" id="gantt-proposals">'+(actor==='field'?'간트 수정안 전송':'간트 수정안 검토')+'</button>':'')+(role==='field'?'<button type="button" class="secondary" id="change-extension">'+text('추가 기간 요청','Request more time')+'</button>':'')+'</div></div><section><h3>일정·작업 변경 요청 <span>최신순</span></h3>'+(data.items.length?'<ul class="request-log-list">'+data.items.map(r=>'<li><button class="request-card" data-request="'+esc(r.id)+'"><span class="request-log-meta"><span class="request-log-direction field">회사 간 요청</span><b>'+esc(kind(r.request_type))+'</b><span class="request-log-waiting">'+esc(requestStatus(r))+'</span></span>'+stages(r)+'<strong>'+esc(r.task_name)+' · ID '+esc(r.source_task_id)+'</strong><span class="request-preview">'+(r.proposed_finish?'요청 종료일 '+date(r.proposed_finish):esc(r.proposed_work||r.reason))+'</span><small>'+stamp(r.created_at)+' &nbsp; 상세·대화 →</small></button></li>').join('')+'</ul>':'<p class="request-log-empty">등록된 변경 요청이 없습니다.</p>')+'</section></div>',{wide:true});
  if(d.el.querySelector('#change-new'))d.el.querySelector('#change-new').onclick=()=>{d.close();compose()};if(d.el.querySelector('#gantt-proposals'))d.el.querySelector('#gantt-proposals').onclick=()=>{d.close();scheduleProposals()};d.el.querySelectorAll('[data-request]').forEach(b=>b.onclick=()=>{d.close();thread(b.dataset.request)});
  const extension=d.el.querySelector('#change-extension');if(extension)extension.onclick=()=>{d.close();return compose(null,true)};
  if(window.AlohaGanttWorkflows&&role==='hq'){
   const toolbar=d.el.querySelector('.request-log-toolbar .demo-actions');
   toolbar.insertAdjacentHTML('beforeend','<button type="button" class="secondary" id="unplanned-work">계획 외 관측 확인<span data-unplanned-count></span></button>');
   const cases=d.el.querySelector('#unplanned-work');cases.onclick=()=>workflows()?.queue();
   api.unplannedWork(site.code,session.schedule_id).then(data=>{
    const context=window.AWSChatContext?.();if(!d.el.isConnected||context?.api&&context.api!==api||context?.site?.code&&context.site.code!==site.code||context?.schedule&&context.schedule!==session.schedule_id)return;
    const count=Number(data.summary?.total_open);cases.querySelector('[data-unplanned-count]').textContent=Number.isSafeInteger(count)&&count>0?' · '+count+'건':'';
   }).catch(error=>{if(d.el.isConnected){cases.disabled=true;cases.title=error.message;}});
  }
 }catch(e){onError(e)}}
 function validateGanttFiles(files){
  if(!files.length||files.length>5)throw Error('간트 수정안 파일을 1~5개 선택하세요.');
  if(files.some(file=>!(/\.(pdf|xlsx)$/i).test(file.name)))throw Error('간트 수정안은 PDF 또는 XLSX 파일로 보내 주세요.');
  if(files.some(file=>file.size<=0||file.size>10*1024*1024))throw Error('각 파일은 비어 있지 않은 10MB 이하 자료여야 합니다.');
 }
 async function scheduleProposals(){try{
  if(role==='viewer')return;
  const [documents,plans]=await Promise.allSettled([api.scheduleProposals(site.code,session.schedule_id),api.ganttRevisions(site.code,session.schedule_id)]);
  if(documents.status==='rejected')throw documents.reason;
  const data=documents.value,canSend=role==='field',versions=plans.status==='fulfilled'?plans.value.items:[];
  const documentIndex=new Map(data.items.map(item=>[item.id,item])),linkedIds=new Set(data.items.map(item=>item.workflow?.linked_revision_id).filter(Boolean));
  const revisionList='<section><h3>'+text('검토 중인 간트 수정안','Schedule revisions under review')+'</h3>'+versions.filter(item=>!linkedIds.has(item.id)).map(item=>'<button type="button" class="request-card" data-revision="'+esc(item.id)+'"><strong>'+esc(item.reason)+'</strong>'+stages(item)+'<small>'+text('변경 내용·확인 상태 보기 →','View changes and confirmation →')+'</small></button>').join('')+(plans.status==='rejected'?'<p role="status">'+text('간트 비교 목록을 불러오지 못했습니다. 원본 수정안 전송은 계속 사용할 수 있습니다.','Revision comparisons are unavailable. Original document delivery remains available.')+'</p>':'')+'</section>';
  const management=role==='hq'&&window.AlohaGanttWorkflows?'<div class="demo-actions"><button type="button" class="primary" id="whole-gantt">전체 간트 비교·반영</button></div>':'';
  const files=items=>(items||[]).map(file=>'<button type="button" class="thread-file" data-proposal-file="'+esc(file.id)+'" data-name="'+esc(file.filename)+'">📎 '+esc(file.filename)+'</button>').join('');
  const documentCard=item=>'<article class="thread-request"><strong data-no-translate>'+esc(item.title)+'</strong><p data-no-translate>'+esc(item.body)+'</p>'+stages(item)+files(item.files)+'<small>전달 완료 · '+stamp(item.created_at)+'</small>'+(item.workflow?.linked_revision_id?'<button type="button" class="secondary" data-revision="'+esc(item.workflow.linked_revision_id)+'">'+text('변경 내용·확인 상태 보기','View changes and confirmation')+'</button>':role==='hq'?'<button type="button" class="secondary" data-source-proposal="'+esc(item.id)+'">'+text('이 원본으로 수정안 작성','Prepare revision from this document')+'</button>':'')+'</article>';
  const history='<section><h3>'+(canSend?'수정안 전달 이력':'받은 간트 수정안')+'</h3>'+(data.items.length?data.items.map(documentCard).join(''):'<p class="field-note">전달된 간트 수정안이 없습니다.</p>')+'<div id="proposal-older"></div><button type="button" class="secondary" id="proposal-more"'+(data.items.length<50?' hidden':'')+'>이전 수정안 더 보기</button></section>';
  const form=canSend?(data.recipients.length?'<form id="gantt-proposal-form" class="live-form"><label>받는 본사<select name="recipient">'+data.recipients.map(org=>'<option value="'+esc(org.id)+'">'+esc(org.name)+'</option>').join('')+'</select></label><label>제목<input name="title" maxlength="160" required value="'+esc(title+' 간트 수정안')+'"></label><label>수정 내용 · 전달 사유<textarea name="body" maxlength="4000" rows="3" required></textarea></label><label>간트 수정안 파일<input name="files" type="file" accept=".pdf,.xlsx" multiple required></label><small>PDF · XLSX · 파일당 10MB · 최대 5개</small><p class="form-error" role="alert"></p><button type="submit" class="primary">본사에 수정안 전송</button></form>':'<p role="status">수정안을 받을 본사 담당자가 연결되어 있지 않습니다.</p>'):'';
  const dialog=U.dialog(canSend?'간트 수정안 전송':'간트 수정안 검토','<div class="request-thread"><div class="thread-top"><button type="button" class="thread-back" id="proposal-back">← 변경 요청 목록</button></div><p>현재 배정된 매장과 공정표에 연결해 전달합니다. 전송한 파일은 본사 확인용이며 기존 확정 일정은 자동으로 바뀌지 않습니다.</p>'+management+form+revisionList+history+'</div>',{wide:true});
  dialog.el.querySelector('#proposal-back').onclick=()=>{dialog.close();requestList()};
  const manage=dialog.el.querySelector('#whole-gantt');if(manage)manage.onclick=()=>{dialog.close();workflows()?.revisions();};
  const bindRevisions=()=>{
   dialog.el.querySelectorAll('[data-revision]').forEach(button=>button.onclick=()=>{dialog.close();workflows()?.openRevision(button.dataset.revision);});
   dialog.el.querySelectorAll('[data-source-proposal]').forEach(button=>button.onclick=()=>{if(role!=='hq')return;const item=documentIndex.get(button.dataset.sourceProposal);if(item){dialog.close();workflows()?.editor({source_proposal_id:item.id,reason:item.body,recipient_org_id:item.from_organization_id});}});
  };bindRevisions();
  const bindFiles=()=>{dialog.el.querySelectorAll('[data-proposal-file]').forEach(button=>button.onclick=async()=>{try{
   const blob=await api.file(site.code,button.dataset.proposalFile),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=button.dataset.name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(error){onError(error)}});};bindFiles();
  let offset=data.items.length;const more=dialog.el.querySelector('#proposal-more');
  more.onclick=async()=>{more.disabled=true;try{
   const page=await api.scheduleProposals(site.code,session.schedule_id,{offset});
   page.items.forEach(item=>documentIndex.set(item.id,item));dialog.el.querySelector('#proposal-older').insertAdjacentHTML('beforeend',page.items.map(documentCard).join(''));bindRevisions();
   offset+=page.items.length;more.hidden=page.items.length<50;bindFiles();
  }catch(error){onError(error)}finally{more.disabled=false}};
  const f=dialog.el.querySelector('#gantt-proposal-form');if(!f)return;
  const id=crypto.randomUUID(),cache=new Map();let sending=false;
  f.onsubmit=async event=>{
   event.preventDefault();if(sending)return;
   const alert=f.querySelector('[role=alert]'),controls=[...f.elements].filter(control=>!control.disabled);alert.textContent='';
   try{
    validateGanttFiles([...f.elements.files.files]);sending=true;controls.forEach(control=>control.disabled=true);
    const body={id,recipient_org_id:f.elements.recipient.value,title:f.elements.title.value,body:f.elements.body.value,file_ids:await attachments(f.elements.files,cache)};
    await api.sendScheduleProposal(site.code,session.schedule_id,body);
    dialog.close();U.toast('간트 수정안을 본사에 전달했습니다.');await scheduleProposals();
   }catch(error){if(f.isConnected)alert.textContent=error.message}
   finally{sending=false;controls.forEach(control=>control.disabled=false)}
  };
 }catch(error){onError(error)}}
 function canAct(r,outcome){
  if(r.status!=='pending'||role==='viewer')return false;
  if(role==='field')return r.workflow?.[outcome==='accept'?'can_confirm':'can_request_changes']===true;
  return r.workflow?(outcome==='accept'?r.workflow.can_apply:r.workflow.can_revise)===true:r.can_decide;
 }
 function requestActions(r){
  const reject=role==='field'?text('보완 요청','Request changes'):text('변경 요청 반려','Reject change request');
  const accept=role==='field'?text('변경 내용 확인','Confirm changes'):r.workflow?.hq==='ok'?text('간트 반영','Apply to schedule'):text('변경 요청 수락·반영','Accept and apply change');
  return '<div class="request-log-actions">'+(canAct(r,'reject')?'<button type="button" class="secondary" data-request-outcome="reject">'+reject+'</button>':'')+(role==='hq'&&r.workflow?.can_revise?'<button type="button" class="secondary" data-request-revise>'+text('수정안 작성','Revise proposal')+'</button>':'')+(canAct(r,'accept')?'<button type="button" class="primary" data-request-outcome="accept">'+accept+'</button>':'')+'</div>';
 }
 function decideRequest(r,outcome,reopen=true,current=()=>true){
  if(!current()||!canAct(r,outcome)||!['accept','reject'].includes(outcome))return;
  const field=role==='field',reject=outcome==='reject';
  const heading=field?(reject?text('변경 보완 요청','Request changes'):text('변경 내용 확인','Confirm changes')):(reject?text('변경 요청 반려','Reject change request'):text('변경 승인·반영','Approve and apply change'));
  const submitLabel=field?(reject?text('보완 요청 보내기','Send change request'):text('확인 기록','Record confirmation')):(reject?text('반려 기록','Record rejection'):text('간트에 반영','Apply to schedule'));
  const decision=U.dialog(heading,'<form id="change-response"><label>'+text('사유','Reason')+(reject?' '+text('(필수)','(required)'):'')+'<textarea name="body" maxlength="4000" '+(reject?'required':'')+'></textarea></label><p>'+ (field?text('현장 확인만 기록합니다. 실제 간트는 중앙관리자가 반영합니다.','This records site confirmation only. HQ applies the schedule.'):text('양측이 확인한 변경을 간트에 반영합니다.','Apply the change confirmed by both sides.'))+'</p><p class="form-error" role="alert"></p><div class="demo-actions"><button class="primary">'+submitLabel+'</button></div></form>');
  const form=decision.el.querySelector('form'),did=crypto.randomUUID();let sending=false;
  form.onsubmit=async e=>{e.preventDefault();if(sending)return;e.submitter.disabled=true;sending=true;try{
   if(!current())throw Error(text('검토 화면이 변경되었습니다. 최신 변경 요청을 다시 확인하세요.','The review context changed. Open the current request again.'));
   const body=form.elements.body.value;if(reject&&!body.trim())throw Error(text('사유를 입력하세요.','Enter a reason.'));
   const payload={id:did,outcome,body,...(r.workflow?{expected_proposal_digest:r.workflow.proposal_digest}:{})};
   if(!field&&!reject&&r.workflow?.hq==='ok')await api.applyChange(site.code,session.schedule_id,r.id,{id:did,body,expected_proposal_digest:r.workflow.proposal_digest});
   else await api.decide(site.code,session.schedule_id,r.id,payload);
   decision.close();await refresh();if(reopen)await thread(r.id);
  }catch(error){form.querySelector('[role=alert]').textContent=error.message;form.querySelector('button').disabled=false}finally{sending=false}};
 }
 function reviseRequest(r){
  if(role!=='hq'||!r.workflow?.can_revise)return;
  const work=r.request_type==='work';
  const dialog=U.dialog(text('수정안 작성','Revise proposal'),'<form class="live-form">'+(work?'<label>'+text('변경할 작업 내용','Proposed work')+'<textarea name="work" maxlength="4000" required>'+esc(r.proposed_work||'')+'</textarea></label>':'<label>'+text('요청 시작일','Proposed start')+'<input name="start" type="date" value="'+esc(r.proposed_start||'')+'"'+(r.request_type==='extension'?' disabled':'')+'></label><label>'+text('요청 종료일','Proposed finish')+'<input name="finish" type="date" value="'+esc(r.proposed_finish||'')+'"></label>')+'<label>'+text('변경 사유','Reason')+'<textarea name="reason" maxlength="4000" required>'+esc(r.reason||'')+'</textarea></label><p>'+text('수정된 내용은 현장이 다시 확인해야 하며, 아직 간트에는 반영되지 않습니다.','The site must confirm the revised content again. This does not apply it to the schedule.')+'</p><p role="alert"></p><button type="submit" class="primary">'+text('수정안 전달','Send revised proposal')+'</button></form>');
  const form=dialog.el.querySelector('form'),id=crypto.randomUUID();let busy=false;
  form.onsubmit=async event=>{event.preventDefault();if(busy)return;busy=true;event.submitter.disabled=true;try{
   await api.reviseChange(site.code,session.schedule_id,r.id,{id,expected_proposal_digest:r.workflow.proposal_digest,reason:form.elements.reason.value,proposed_work:work?form.elements.work.value:null,proposed_start:work||r.request_type==='extension'?null:form.elements.start.value||null,proposed_finish:work?null:form.elements.finish.value||null});
   dialog.close();await refresh();await thread(r.id);
  }catch(error){form.querySelector('[role=alert]').textContent=error.message;}finally{busy=false;if(form.isConnected)event.submitter.disabled=false;}};
 }
 async function mountRequestReview(anchor,request,task,events,current=()=>true){
  if(!anchor.isConnected||!current())return;
  try{
   const r=await api.requestDetail(site.code,session.schedule_id,request.id);
   if(!anchor.isConnected||!current())return;
   if(r.id!==request.id||r.task_id!==task.id||r.task_id!==request.task_id)throw Error('변경 요청의 작업 연결을 확인할 수 없습니다.');
   const before=AWSView.baseline({...task,start:task.planned_start,finish:task.planned_finish},events,r);
   const dates=r.request_type==='work'?'<p class="inline-request-work"><strong>'+text('변경할 작업 내용','Proposed work')+'</strong><br>'+esc(r.proposed_work||'')+'</p>':'<div class="request-dates"><span>'+text('기존 일정','Current schedule')+' <b>'+date(before.start)+' ~ '+date(before.finish)+'</b></span><span>'+text('요청 일정','Requested schedule')+' <b>'+date(r.proposed_start||before.start)+' ~ '+date(r.proposed_finish||before.finish)+'</b></span></div>';
   anchor.innerHTML=dates+stages(r)+requestActions(r);
   anchor.querySelectorAll('[data-request-outcome]').forEach(button=>button.onclick=()=>decideRequest(r,button.dataset.requestOutcome,false,()=>anchor.isConnected&&current()));
   const revise=anchor.querySelector?.('[data-request-revise]');if(revise)revise.onclick=()=>reviseRequest(r);
  }catch(error){if(anchor.isConnected&&current())anchor.innerHTML='<p class="form-error" role="alert">'+esc(error.message)+'</p>'}
 }
 async function thread(id){try{
  const r=await api.requestDetail(site.code,session.schedule_id,id),cache=new Map();
  const [t,h]=await Promise.all([api.taskDetail(site.code,session.schedule_id,r.task_id),api.history(site.code,session.schedule_id,r.task_id)]);
  const before=AWSView.baseline(t,h.items,r);
  const dates=r.request_type==='work'?'':r.request_type==='extension'?'<div class="request-dates"><span>기존 종료일 <b>'+date(before.finish)+'</b></span><span>요청 종료일 <b>'+date(r.proposed_finish)+'</b></span></div>':'<div class="request-dates"><span>기존 일정 <b>'+date(before.start)+' ~ '+date(before.finish)+'</b></span><span>요청 일정 <b>'+date(r.proposed_start)+' ~ '+date(r.proposed_finish)+'</b></span></div>';
  const raster=file=>/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(file.id)&&/\.(?:jpe?g|png|webp|gif|avif)$/i.test(file.filename||'');
  const fileLinks=files=>'<div class="request-attachments">'+(files||[]).map(f=>raster(f)?'<button type="button" class="thread-photo" data-file="'+esc(f.id)+'" data-name="'+esc(f.filename)+'"><span class="photo-original-frame" data-media-state="loading"><img data-request-photo="'+esc(f.id)+'" alt="'+esc(f.filename)+'"><span class="request-photo-status">'+text('사진 불러오는 중…','Loading photo…')+'</span></span><span class="request-photo-name" data-no-translate>'+esc(f.filename)+'</span></button>':'<button type="button" class="thread-file" data-file="'+esc(f.id)+'" data-name="'+esc(f.filename)+'">📎 '+esc(f.filename)+'</button>').join('')+'</div>';
  let photos;
  const opened=r.messages.find(m=>m.details?.kind==='request_opened'),messages=r.messages.filter(m=>m!==opened);
  const d=U.dialog('변경 요청 상세','<div class="request-thread"><div class="thread-top"><button class="thread-back" id="thread-back">← 요청 목록</button><span class="thread-status">'+esc(requestStatus(r))+'</span></div><div class="thread-heading"><span>'+esc(kind(r.request_type))+'</span><h3>'+esc(r.task_name)+' <small>ID '+esc(r.source_task_id)+'</small></h3>'+(role==='field'?'<button type="button" class="secondary" id="request-extension">'+text('이 작업 추가 기간 요청','Request more time for this task')+'</button>':'')+'</div>'+dates+'<div class="thread-request"><strong>요청 내용</strong><p>'+esc(r.proposed_work||r.reason)+'</p>'+(r.proposed_work?'<strong>변경 사유</strong><p>'+esc(r.reason)+'</p>':'')+fileLinks(opened?.files)+'<small>신청 · '+stamp(r.created_at)+'</small></div>'+stages(r)+requestActions(r)+'<div class="thread-divider">대화 · 첨부파일</div><div class="thread-messages">'+(messages.map(m=>'<article class="thread-message"><div class="thread-meta"><b>'+esc(eventTitle(m))+'</b><time>'+stamp(m.occurred_at)+'</time></div><p>'+esc(m.body||'')+'</p>'+fileLinks(m.files)+'</article>').join('')||'<p class="thread-empty">요청에 대해 대화를 시작해 보세요.</p>')+'</div><form id="thread-form" class="thread-compose"><label for="thread-text">메시지</label><textarea id="thread-text" name="body" maxlength="4000" placeholder="상대방에게 전달할 내용을 입력하세요."></textarea><div class="thread-compose-bottom"><label class="file-pick">📎 파일 첨부<input name="files" type="file" multiple></label><span>파일당 10MB · 최대 5개</span><button class="primary">보내기</button></div><div class="file-names" aria-live="polite"></div><p class="form-error" role="alert"></p></form></div>',{wide:true,onClose:()=>photos?.dispose()});
  const imageNodes=d.el.querySelectorAll('[data-request-photo]');if(imageNodes.length)photos=window.ProjectPhotoLoader?.create({api});
  imageNodes.forEach(img=>{
   const button=img.closest('.thread-photo'),status=button.querySelector('.request-photo-status');
   img.onload=()=>{if(d.el.isConnected){button.dataset.loaded='true';status.textContent=text('눌러서 원본 받기','Download original');}};
   img.onerror=()=>{if(d.el.isConnected){button.dataset.loaded='false';status.textContent=text('미리보기 실패 · 눌러서 원본 받기','Preview unavailable · download original');}};
   if(photos)photos.bind(img,{site:site.code,id:img.dataset.requestPhoto});else img.onerror();
  });
  const extension=d.el.querySelector('#request-extension');if(extension)extension.onclick=()=>{d.close();return compose(t,true)};
  d.el.querySelector('#thread-back').onclick=()=>{d.close();requestList()};const f=d.el.querySelector('form'),mid=crypto.randomUUID();
  f.elements.files.onchange=()=>d.el.querySelector('.file-names').textContent=Array.from(f.elements.files.files).map(x=>x.name).join(', ');
  f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{await api.message(site.code,session.schedule_id,id,{id:mid,body:f.elements.body.value,file_ids:await attachments(f.elements.files,cache)});d.close();await thread(id)}catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
  d.el.querySelectorAll('[data-request-outcome]').forEach(b=>b.onclick=()=>decideRequest(r,b.dataset.requestOutcome));
  const revise=d.el.querySelector('[data-request-revise]');if(revise)revise.onclick=()=>reviseRequest(r);
  d.el.querySelectorAll('[data-file]').forEach(b=>b.onclick=async()=>{try{const blob=await api.file(site.code,b.dataset.file);if(!d.el.isConnected)return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=b.dataset.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){onError(e)}});
 }catch(e){onError(e)}}
 return {classify,classifyList,compose,requestList,thread,mountRequestReview,statusLabel,scheduleProposals,notice:anchor=>workflows()?.mountNotice(anchor)};
};
