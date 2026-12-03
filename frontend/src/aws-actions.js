/* Original request-card/thread presentation backed exclusively by scoped APIs. */
window.AWSActions=({api,session,site,refresh,onError,getTasks,week=()=>7,actor='hq'})=>{
 const U=window.DemoUI,esc=window.ALOHA.esc;
 const title=site.code==='brea-weekly-test-20261109'?'브레아 매장':site.name;
 const statusLabel=s=>({pending:'검토 대기',accepted:'수락 · 적용 대기',applied:'수락 · 적용 완료',rejected:'반려'}[s]||s);
 const kind=s=>({extension:'일정 변경 · 추가 기간 요청',schedule:'일정 변경 요청',work:'작업 변경 요청'}[s]||s);
 const date=d=>d?esc(String(d).replaceAll('-','.')):'기록 없음';
 const stamp=d=>d?esc(new Intl.DateTimeFormat('ko-KR',{timeZone:site.timezone,dateStyle:'short',timeStyle:'short'}).format(new Date(d))):'시각 미기록';
 const taskRows=async()=>getTasks?getTasks():(await api.tasks(site.code,session.schedule_id)).items;
 const eventLabel=s=>({message:'대화',request_accept:'요청 수락',request_reject:'요청 반려',schedule_apply:'일정 반영',work_apply:'작업 변경 반영'}[s]||s);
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
 async function compose(selected){try{
  const [tasks,orgs]=await Promise.all([taskRows(),api.participants(site.code)]);if(!tasks.length)throw Error('요청할 작업이 없습니다.');if(!orgs.length)throw Error('요청을 받을 회사가 연결되지 않았습니다.');
  const d=U.dialog('변경 요청 작성','<form id="change-form"><p class="request-log-intro">'+(actor==='hq'?'본사 관리자':'현장 담당자')+'</p><label>요청 대상 작업<select name="task">'+tasks.map(t=>'<option value="'+esc(t.id)+'">ID '+esc(t.source_task_id)+' · '+esc(t.task_name)+'</option>').join('')+'</select></label><div class="current-schedule" id="current-schedule"></div><label>받는 회사<select name="org">'+orgs.map(o=>'<option value="'+esc(o.id)+'">'+esc(o.name)+'</option>').join('')+'</select></label><label>요청 구분<select name="kind"><option value="extension">추가 기간 요청</option><option value="schedule">일정 변경</option><option value="work">작업 변경</option></select></label><div class="proposal-dates"><label>요청 시작일<input type="date" name="start"></label><label>요청 종료일<input type="date" name="finish"></label></div><label id="proposed-work" hidden>변경할 작업 내용<textarea name="work" maxlength="4000"></textarea></label><label>변경 사유<textarea name="reason" maxlength="4000" required></textarea></label><label>관련 파일<input type="file" name="files" multiple></label><small>파일당 10MB · 최대 5개</small><div class="demo-actions"><button class="primary">요청 등록</button></div><p role="alert" class="form-error"></p></form>');
  const f=d.el.querySelector('form'),id=crypto.randomUUID(),cache=new Map();if(selected)f.elements.task.value=selected.id;
  const updateDates=()=>{const t=tasks.find(t=>t.id===f.elements.task.value);f.elements.start.value=t.planned_start;f.elements.finish.value=t.planned_finish;d.el.querySelector('#current-schedule').textContent='현재 계획 일정 '+t.planned_start+' ~ '+t.planned_finish;};
  const updateKind=()=>{const work=f.elements.kind.value==='work';d.el.querySelector('.proposal-dates').hidden=work;d.el.querySelector('#proposed-work').hidden=!work;f.elements.work.required=work;f.elements.start.disabled=f.elements.kind.value!=='schedule';f.elements.finish.required=!work;};
  f.elements.task.onchange=updateDates;f.elements.kind.onchange=updateKind;updateDates();updateKind();
  f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{
   const t=tasks.find(t=>t.id===f.elements.task.value),k=f.elements.kind.value;
   const r=await api.createChange(site.code,session.schedule_id,t.id,{id,recipient_org_id:f.elements.org.value,request_type:k,expected_start:t.planned_start,expected_finish:t.planned_finish,proposed_start:k==='schedule'?f.elements.start.value:null,proposed_finish:k==='work'?null:f.elements.finish.value,proposed_work:k==='work'?f.elements.work.value:null,reason:f.elements.reason.value,file_ids:await attachments(f.elements.files,cache)});
   d.close();await refresh();await thread(r.id);
  }catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
 }catch(e){onError(e)}}
 async function requestList(){try{
  const data=await api.changeRequests(site.code,session.schedule_id);
  const d=U.dialog(title+' · 변경 요청','<div class="request-log"><p class="request-log-intro">요청을 선택하면 변경 내용과 주고받은 대화, 첨부파일을 확인할 수 있습니다.</p><div class="request-log-toolbar"><strong>'+(actor==='hq'?'본사 관리자':'현장 담당자')+'</strong><button class="primary" id="change-new">+ 변경 요청 작성</button></div><section><h3>일정·작업 변경 요청 <span>최신순</span></h3>'+(data.items.length?'<ul class="request-log-list">'+data.items.map(r=>'<li><button class="request-card" data-request="'+esc(r.id)+'"><span class="request-log-meta"><span class="request-log-direction field">회사 간 요청</span><b>'+esc(kind(r.request_type))+'</b><span class="request-log-waiting">'+esc(statusLabel(r.status))+'</span></span><strong>'+esc(r.task_name)+' · ID '+esc(r.source_task_id)+'</strong><span class="request-preview">'+(r.proposed_finish?'요청 종료일 '+date(r.proposed_finish):esc(r.proposed_work||r.reason))+'</span><small>'+stamp(r.created_at)+' &nbsp; 상세·대화 →</small></button></li>').join('')+'</ul>':'<p class="request-log-empty">등록된 변경 요청이 없습니다.</p>')+'</section></div>',{wide:true});
  d.el.querySelector('#change-new').onclick=()=>{d.close();compose()};d.el.querySelectorAll('[data-request]').forEach(b=>b.onclick=()=>{d.close();thread(b.dataset.request)});
 }catch(e){onError(e)}}
 async function thread(id){try{
  const r=await api.requestDetail(site.code,session.schedule_id,id),cache=new Map();
  const [t,h]=await Promise.all([api.taskDetail(site.code,session.schedule_id,r.task_id),api.history(site.code,session.schedule_id,r.task_id)]);
  const before=AWSView.baseline(t,h.items,r);
  const dates=r.request_type==='work'?'':r.request_type==='extension'?'<div class="request-dates"><span>기존 종료일 <b>'+date(before.finish)+'</b></span><span>요청 종료일 <b>'+date(r.proposed_finish)+'</b></span></div>':'<div class="request-dates"><span>기존 일정 <b>'+date(before.start)+' ~ '+date(before.finish)+'</b></span><span>요청 일정 <b>'+date(r.proposed_start)+' ~ '+date(r.proposed_finish)+'</b></span></div>';
  const fileLinks=files=>(files||[]).map(f=>'<button class="thread-file" data-file="'+esc(f.id)+'" data-name="'+esc(f.filename)+'">📎 '+esc(f.filename)+'</button>').join('');
  const opened=r.messages.find(m=>m.details?.kind==='request_opened'),messages=r.messages.filter(m=>m!==opened);
  const d=U.dialog('변경 요청 상세','<div class="request-thread"><div class="thread-top"><button class="thread-back" id="thread-back">← 요청 목록</button><span class="thread-status">'+esc(statusLabel(r.status))+'</span></div><div class="thread-heading"><span>'+esc(kind(r.request_type))+'</span><h3>'+esc(r.task_name)+' <small>ID '+esc(r.source_task_id)+'</small></h3></div>'+dates+'<div class="thread-request"><strong>요청 내용</strong><p>'+esc(r.proposed_work||r.reason)+'</p>'+(r.proposed_work?'<strong>변경 사유</strong><p>'+esc(r.reason)+'</p>':'')+fileLinks(opened?.files)+'<small>신청 · '+stamp(r.created_at)+'</small></div>'+(r.can_decide?'<div class="request-log-actions"><button class="secondary" data-outcome="reject">반려</button><button class="primary" data-outcome="accept">수락하고 일정 반영</button></div>':'')+'<div class="thread-divider">대화 · 첨부파일</div><div class="thread-messages">'+(messages.map(m=>'<article class="thread-message"><div class="thread-meta"><b>'+esc(eventLabel(m.event_type))+'</b><time>'+stamp(m.occurred_at)+'</time></div><p>'+esc(m.body||'')+'</p>'+fileLinks(m.files)+'</article>').join('')||'<p class="thread-empty">요청에 대해 대화를 시작해 보세요.</p>')+'</div><form id="thread-form" class="thread-compose"><label for="thread-text">메시지</label><textarea id="thread-text" name="body" maxlength="4000" placeholder="상대방에게 전달할 내용을 입력하세요."></textarea><div class="thread-compose-bottom"><label class="file-pick">📎 파일 첨부<input name="files" type="file" multiple></label><span>파일당 10MB · 최대 5개</span><button class="primary">보내기</button></div><div class="file-names" aria-live="polite"></div><p class="form-error" role="alert"></p></form></div>',{wide:true});
  d.el.querySelector('#thread-back').onclick=()=>{d.close();requestList()};const f=d.el.querySelector('form'),mid=crypto.randomUUID();
  f.elements.files.onchange=()=>d.el.querySelector('.file-names').textContent=Array.from(f.elements.files.files).map(x=>x.name).join(', ');
  f.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{await api.message(site.code,session.schedule_id,id,{id:mid,body:f.elements.body.value,file_ids:await attachments(f.elements.files,cache)});d.close();await thread(id)}catch(e){f.querySelector('[role=alert]').textContent=e.message;f.querySelector('button').disabled=false}};
  d.el.querySelectorAll('[data-outcome]').forEach(b=>b.onclick=()=>{
   const outcome=b.dataset.outcome;d.close();const decision=U.dialog(outcome==='reject'?'변경 요청 반려':'변경 요청 수락','<form id="change-response"><label>결정 사유 '+(outcome==='reject'?'(필수)':'(선택)')+'<textarea name="body" maxlength="4000" '+(outcome==='reject'?'required':'')+'></textarea></label><p>수락 후 적용된 일정은 다음 주차의 조회·보고서에 반영됩니다.</p><p class="form-error" role="alert"></p><div class="demo-actions"><button class="primary">'+(outcome==='reject'?'반려 기록':'수락하고 반영')+'</button></div></form>');
   const form=decision.el.querySelector('form'),did=crypto.randomUUID();form.onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{await api.decide(site.code,session.schedule_id,id,{id:did,outcome,body:form.elements.body.value});decision.close();await refresh();await thread(id)}catch(e){form.querySelector('[role=alert]').textContent=e.message;form.querySelector('button').disabled=false}};
  });
  d.el.querySelectorAll('[data-file]').forEach(b=>b.onclick=async()=>{try{const blob=await api.file(site.code,b.dataset.file),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=b.dataset.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){onError(e)}});
 }catch(e){onError(e)}}
 return {classify,classifyList,compose,requestList,thread,statusLabel};
};
