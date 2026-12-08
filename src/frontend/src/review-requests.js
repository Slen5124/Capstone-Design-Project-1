(() => {
  if(location.pathname.includes('02-field-submission')&&['api','aws'].includes(new URLSearchParams(location.search).get('mode')))return;
  const A=window.ALOHA,U=window.DemoUI,esc=A.esc;
  const field=location.pathname.includes('02-field-submission'),actor=field?'field':'hq';
  const person={field:'현장 담당자',hq:'본사 관리자'};
  const direction={field:'현장 → 본사',hq:'본사 → 현장'};
  const kind={schedule:'일정 변경',work:'작업 변경'};
  const status={pending:'검토 대기',approved:'수락',rejected:'반려',superseded:'새 요청으로 대체'};
  const tasks=()=>A.effectiveTasks();
  const stamp=at=>at?esc(at.slice(0,16).replace('T',' ').replaceAll('-','.')):'시각 미기록';
  const date=value=>value?esc(value.replaceAll('-','.')):'미입력';
  async function filesFrom(input){
    const files=Array.from(input.files||[]);
    if(files.length>3||files.some(f=>f.size>1024*1024))throw Error('파일당 1MB 이하로 3개까지 첨부할 수 있습니다.');
    return Promise.all(files.map(file=>new Promise((resolve,reject)=>{
      const reader=new FileReader();reader.onload=()=>resolve({name:file.name,data:'data:application/octet-stream;base64,'+String(reader.result).split(',')[1]});reader.onerror=()=>reject(Error('파일을 읽지 못했습니다.'));reader.readAsDataURL(file);
    })));
  }
  function open(){
    const state=A.read(),records=(state.changeRequests||[]).slice().reverse();
    const taskById=new Map(tasks().map(t=>[t.id,t]));
    const items=records.map(item=>{
      const task=taskById.get(item.taskId),count=(state.requestMessages?.[item.id]||[]).length;
      return '<li><button class="request-card" data-thread="'+esc(item.id)+'"><span class="request-log-meta"><span class="request-log-direction '+esc(item.direction)+'">'+direction[item.direction]+'</span><b>'+kind[item.kind]+' 요청</b><span class="request-log-waiting">'+status[item.status]+'</span></span><strong>'+esc(task?.name||'작업')+' · ID '+esc(item.taskId)+'</strong><span class="request-preview">'+esc(item.details)+'</span><small>'+stamp(item.at)+' · 대화 '+count+'건 &nbsp; →</small></button></li>';
    }).join('');
    const extensions=A.extensionRequests().map(e=>{const id=e.taskId,task=taskById.get(id),count=(state.requestMessages?.[e.id]||[]).length;return '<li><button class="request-card" data-thread="'+esc(e.id)+'"><span class="request-log-meta"><span class="request-log-direction field">현장 → 본사</span><b>일정 변경 · 추가 기간 요청</b><span class="request-log-waiting">'+status[e.state]+'</span></span><strong>'+esc(task?.name||'작업')+' · ID '+esc(id)+'</strong><span class="request-preview">기존 '+date(e.original)+' → 요청 '+date(e.end)+'</span><small>대화 '+count+'건 &nbsp; →</small></button></li>';}).join('');
    const earlier=state.events.filter(e=>e.action==='추가 기간 요청'&&!e.requestId).map(e=>'<li class="request-log-item"><div class="request-log-meta"><span class="request-log-direction field">현장 → 본사</span><b>이전 추가 기간 요청</b><time>'+stamp(e.at)+'</time></div><strong>ID '+esc(e.taskId)+'</strong><p class="request-log-reason">'+esc(e.reason)+'</p></li>').join('');
    const d=U.dialog('브레아 매장 · 변경 요청','<div class="request-log"><p class="request-log-intro">요청을 선택하면 변경 내용과 주고받은 대화, 첨부파일을 확인할 수 있습니다.</p><div class="request-log-toolbar"><strong>'+person[actor]+'</strong><button class="primary" id="change-new">+ 변경 요청 작성</button></div><section><h3>일정·작업 변경 요청 <span>최신순</span></h3>'+(items||extensions||earlier?'<ul class="request-log-list">'+items+extensions+earlier+'</ul>':'<p class="request-log-empty">등록된 변경 요청이 없습니다.</p>')+'</section></div>',{wide:true});
    d.el.querySelector('#change-new').onclick=()=>{d.close();compose();};
    d.el.querySelectorAll('[data-thread]').forEach(button=>button.onclick=()=>{d.close();thread(button.dataset.thread);});
  }
  function thread(id){
    const state=A.read(),ext=id.startsWith('extension:');
    const item=(ext?A.extensionRequests():state.changeRequests||[]).find(r=>r.id===id);
    if(!item){U.toast('요청을 찾지 못했습니다.');return;}
    const taskId=item.taskId,task=tasks().find(t=>t.id===taskId);
    const label=ext?'일정 변경 · 추가 기간 요청':kind[item.kind]+' 요청';
    const stateLabel=status[ext?item.state:item.status];
    const dates=ext?'<div class="request-dates"><span>기존 종료일 <b>'+date(item.original)+'</b></span><span>요청 종료일 <b>'+date(item.end)+'</b></span></div>':item.kind==='schedule'?'<div class="request-dates"><span>기존 일정 <b>'+date(task?.start)+' ~ '+date(task?.originalFinish)+'</b></span><span>요청 일정 <b>'+date(item.schedule?.start)+' ~ '+date(item.schedule?.end)+'</b></span></div>':'';
    const response=(ext?item.reviewReason:item.response)||'';
    const requestText=ext?item.reason:item.details;
    const messages=(state.requestMessages?.[id]||[]).map(m=>({at:m.at,html:'<article class="thread-message '+(m.actor===actor?'mine':'theirs')+'"><div class="thread-meta"><b>'+person[m.actor]+'</b><time>'+stamp(m.at)+'</time></div>'+(m.body?'<p>'+esc(m.body)+'</p>':'')+(m.attachments||[]).map(f=>'<a class="thread-file" download="'+esc(f.name)+'" href="'+esc(f.data)+'">📎 '+esc(f.name)+' ↓</a>').join('')+'</article>'}));
    const decided=['approved','rejected'].includes(ext?item.state:item.status);
    const decisionActor=ext?'hq':item.direction==='hq'?'field':'hq';
    const decisionMessage=decided?'<article class="thread-message '+(decisionActor===actor?'mine':'theirs')+'"><div class="thread-meta"><b>'+person[decisionActor]+'</b><time>'+stamp(ext?item.reviewedAt:item.respondedAt)+'</time></div><p><strong>'+esc(stateLabel||'처리')+'</strong>'+(response?' · '+esc(response):'')+'</p></article>':'';
    if(decisionMessage)messages.push({at:(ext?item.reviewedAt:item.respondedAt)||'',html:decisionMessage});
    const conversation=messages.sort((a,b)=>a.at.localeCompare(b.at)).map(m=>m.html).join('');
    const canDecide=!ext&&item.status==='pending'&&item.direction!==actor;
    const actions=canDecide?'<button class="secondary" data-decision="reject">반려</button><button class="primary" data-decision="accept">수락</button>':ext&&!field&&item.state==='pending'?'<a class="secondary" href="00-site-overview.html?view=all&amp;task='+encodeURIComponent(taskId)+'">간트에서 요청 검토 →</a>':'';
    const d=U.dialog('변경 요청 상세','<div class="request-thread"><div class="thread-top"><button class="thread-back" id="thread-back">← 요청 목록</button><span class="thread-status">'+esc(stateLabel||'')+'</span></div><div class="thread-heading"><span>'+esc(label)+'</span><h3>'+esc(task?.name||'작업')+' <small>ID '+esc(taskId)+'</small></h3></div>'+dates+'<div class="thread-request"><strong>요청 내용</strong><p>'+esc(requestText)+'</p>'+(item.reason&&!ext?'<strong>변경 사유</strong><p>'+esc(item.reason)+'</p>':'')+'<small>'+direction[ext?'field':item.direction]+' · '+stamp(item.at)+'</small></div>'+(actions?'<div class="request-log-actions">'+actions+'</div>':'')+'<div class="thread-divider">대화 · 첨부파일</div><div class="thread-messages">'+(conversation||'<p class="thread-empty">요청에 대해 대화를 시작해 보세요.</p>')+'</div><form id="thread-form" class="thread-compose"><label for="thread-text">메시지</label><textarea id="thread-text" maxlength="2000" placeholder="상대방에게 전달할 내용을 입력하세요."></textarea><div class="thread-compose-bottom"><label class="file-pick">📎 파일 첨부<input type="file" id="thread-files" multiple></label><span>파일당 1MB · 최대 3개</span><button class="primary">보내기</button></div><div class="file-names" aria-live="polite"></div><p class="form-error" role="alert"></p></form></div>',{wide:true});
    d.el.querySelector('#thread-back').onclick=()=>{d.close();open();};
    const input=d.el.querySelector('#thread-files');input.onchange=()=>{d.el.querySelector('.file-names').textContent=Array.from(input.files).map(f=>f.name).join(' · ');};
    d.el.querySelector('#thread-form').onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{const attachments=await filesFrom(input);A.addRequestMessage(id,actor,d.el.querySelector('#thread-text').value,attachments);d.close();thread(id);}catch(err){d.el.querySelector('.form-error').textContent=err.message;button.disabled=false;}};
    d.el.querySelectorAll('[data-decision]').forEach(button=>button.onclick=()=>{const approved=button.dataset.decision==='accept';d.close();decision(id,approved);});
  }
  function decision(id,approved){
    const d=U.dialog(approved?'변경 요청 수락':'변경 요청 반려','<form id="change-response"><label>응답 내용 '+(approved?'(선택)':'(필수)')+'<textarea maxlength="1000" '+(approved?'':'required')+'></textarea></label><div class="demo-actions"><button class="primary">'+(approved?'수락 기록':'반려 기록')+'</button></div><p class="form-error" role="alert"></p></form>');
    d.el.querySelector('form').onsubmit=e=>{e.preventDefault();try{A.decideChangeRequest(id,actor,approved,d.el.querySelector('textarea').value);d.close();thread(id);}catch(err){d.el.querySelector('.form-error').textContent=err.message;}};
  }
  function compose(){
    const options=tasks().map(t=>'<option value="'+esc(t.id)+'">ID '+esc(t.id)+' · '+esc(t.name)+'</option>').join('');
    const d=U.dialog('변경 요청 작성','<form id="change-form"><p class="request-log-intro">'+person[actor]+' → '+person[field?'hq':'field']+'</p><label>요청 대상 작업<select name="task">'+options+'</select></label><div class="current-schedule" id="current-schedule"></div><label>요청 구분<select name="kind"><option value="schedule">일정 변경</option><option value="work">작업 변경</option></select></label><div class="proposal-dates"><label>요청 시작일<input type="date" name="start"></label><label>요청 종료일<input type="date" name="end"></label></div><label>변경할 내용<textarea name="details" required maxlength="2000" placeholder="현재 작업에서 바꾸고 싶은 내용을 적어 주세요."></textarea></label><label>변경 사유<textarea name="reason" maxlength="2000" placeholder="변경이 필요한 사유를 적어 주세요."></textarea></label><label>관련 파일<input type="file" name="files" multiple></label><small>파일당 1MB · 최대 3개</small><div class="demo-actions"><button class="primary">'+(field?'본사에 요청':'현장에 요청')+'</button></div><p class="form-error" role="alert"></p></form>');
    const form=d.el.querySelector('form'),task=new URLSearchParams(location.search).get('task');if(task&&tasks().some(t=>t.id===task))form.elements.task.value=task;
    const update=()=>{const t=tasks().find(x=>x.id===form.elements.task.value);d.el.querySelector('#current-schedule').textContent='현재 계획 일정  '+t.start+' ~ '+t.originalFinish;d.el.querySelector('.proposal-dates').hidden=form.elements.kind.value!=='schedule';};
    form.elements.task.onchange=update;form.elements.kind.onchange=update;update();
    form.onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{const attachments=await filesFrom(form.elements.files);const before=new Set((A.read().changeRequests||[]).map(r=>r.id));const result=A.createChangeRequest(form.elements.task.value,actor,form.elements.kind.value,form.elements.details.value,{start:form.elements.start.value,end:form.elements.end.value,reason:form.elements.reason.value,attachments});const created=result.changeRequests.find(r=>!before.has(r.id));d.close();thread(created.id);}catch(err){d.el.querySelector('.form-error').textContent=err.message;button.disabled=false;}};
  }
  document.addEventListener('click',e=>{if(e.target.closest('[data-request-history]'))open();});
  if(field){const button=document.createElement('button');button.type='button';button.className='plain-history';button.dataset.requestHistory='';button.textContent='일정·작업 변경 요청';document.querySelector('.field-return')?.append(button);}
})();
