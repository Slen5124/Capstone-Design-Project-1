window.AWSScheduleIntake=({api,site,onComplete=()=>{}})=>{
 const U=window.DemoUI,esc=window.ALOHA.esc,notified=new Set();let closed=false,timer;
 const d=U.dialog('공정표 등록 · 처리 이력','<p>공정표 PDF를 올리면 원본을 보관하고 작업·날짜를 추출합니다. 접수부터 검토·등록까지의 기록을 여기에서 확인할 수 있습니다.</p><form id="schedule-upload"><label>공정표 PDF<input type="file" accept="application/pdf,.pdf" required></label><button class="primary">공정표 업로드</button></form><p class="form-error" role="alert"></p><div id="schedule-jobs"></div>',{wide:true,onClose:()=>{closed=true;clearTimeout(timer)}});
 const root=d.el,box=root.querySelector('#schedule-jobs'),error=root.querySelector('.form-error');
 const labels={queued:'분석 대기',processing:'PDF 분석 중',needs_review:'추출 완료 · 원본 검토 필요',completed:'간트 등록 완료',failed:'분석 실패 · 원본 확인 필요',conflict:'기존 공정표 확인 필요'};
 const events={uploaded:'PDF 접수',upload_reused:'동일 원본 재접수',review_submitted:'본사 검토 결과 제출',queued:'처리 대기',processing:'분석 시작',needs_review:'추출 완료 · 검토 대기',completed:'간트 등록 완료',failed:'처리 실패',conflict:'기존 일정과 충돌'};
 const stamp=value=>{if(!value)return '—';try{return new Intl.DateTimeFormat('sv-SE',{timeZone:site.timezone||'UTC',dateStyle:'short',timeStyle:'medium'}).format(new Date(value))}catch{return '—'}};
 function card(j){
  const prefix='/gateway/hq/api/v1/sites/'+encodeURIComponent(site.code)+'/schedule-imports/'+j.id;
  const history=j.history||[];
  return '<section class="schedule-job" data-job="'+esc(j.id)+'" data-revision="'+esc(j.updated_at)+'"><h3 data-no-translate="true">'+esc(j.filename)+'</h3><strong>'+esc(labels[j.status]||'상태 확인 필요')+'</strong><p class="schedule-file-meta"><span>'+(j.created_at?'접수':'마지막 변경')+' <time datetime="'+esc(j.created_at||j.updated_at)+'">'+esc(stamp(j.created_at||j.updated_at))+'</time></span>'+(j.size_bytes?'<span>'+Math.max(1,Math.round(j.size_bytes/1024))+' KB</span>':'')+'</p><p>'+((j.row_count!=null)?'원본 '+j.row_count+'행 · 추출 작업 '+j.task_count+'개':'')+'</p><div class="demo-actions"><a class="secondary" href="'+prefix+'/artifacts/original.pdf" target="_blank" rel="noopener">원본 PDF</a>'+(j.row_count!=null?'<a class="secondary" href="'+prefix+'/artifacts/draft.json" target="_blank" rel="noopener">추출 JSON</a>':'')+'</div><details class="schedule-history-details"><summary>처리 이력 · '+history.length+'건</summary><p class="muted">현장 현지 시간 기준</p><ol class="schedule-history">'+history.map(e=>'<li><strong>'+esc(events[e.action]||labels[e.status]||'상태 변경')+'</strong><time datetime="'+esc(e.at)+'">'+esc(stamp(e.at))+'</time><span data-no-translate="true">'+esc(e.actor_name==='처리 서비스'?'자동 처리':e.actor_name||'자동 처리')+'</span></li>').join('')+'</ol>'+(!history.length?'<p>이전 접수 건입니다. 이후 처리부터 상세 이력이 기록됩니다.</p>':'')+'</details>'+(j.status==='needs_review'?'<details><summary>검토 결과 적용</summary><p>원본 페이지·누락 행·날짜·선후 관계를 확인한 검토 결과 파일을 선택하세요.</p><form data-review><input type="file" accept="application/json,.json" required><label><input type="checkbox" required> 원본과 추출 결과를 대조했습니다.</label><button class="primary">검토 결과 등록</button></form></details>':'')+'</section>';
 }
 async function load(){
  try{
   api.invalidate();const jobs=(await api.scheduleImports(site.code)).items;if(closed)return;
   if(!jobs.length)box.innerHTML='<p>접수한 공정표가 없습니다.</p>';
   else{
    if(!box.querySelector('[data-job]'))box.replaceChildren();
    for(const j of jobs){const old=box.querySelector('[data-job="'+j.id+'"]');if(!old)box.insertAdjacentHTML('beforeend',card(j));else if(old.dataset.revision!==j.updated_at)old.outerHTML=card(j)}
   }
   box.querySelectorAll('[data-review]').forEach(f=>f.onsubmit=async e=>{
    e.preventDefault();const button=f.querySelector('button');button.disabled=true;
    try{const file=f.querySelector('[type=file]').files[0];if(file.size>4*1024*1024)throw Error('검토 파일은 4MiB 이하로 선택하세요.');const input=JSON.parse(await file.text());await api.request(api.site(site.code)+'/schedule-imports/'+f.closest('[data-job]').dataset.job+'/review',{method:'POST',body:{reviewed:true,input}});await load()}
    catch(err){error.textContent=err.message;button.disabled=false}
   });
   if(jobs.some(j=>['queued','processing'].includes(j.status)))timer=setTimeout(load,2500);
   for(const j of jobs)if(j.status==='completed'&&!notified.has(j.id)){notified.add(j.id);Promise.resolve(onComplete()).catch(e=>{if(!closed)error.textContent=e.message})}
  }catch(e){if(!closed)error.textContent=e.message}
 }
 root.querySelector('#schedule-upload').onsubmit=async e=>{
  e.preventDefault();const form=e.currentTarget,button=form.querySelector('button');button.disabled=true;error.textContent='';
  try{await api.uploadSchedule(site.code,form.querySelector('input').files[0]);form.reset();clearTimeout(timer);await load()}
  catch(e){error.textContent=e.message}finally{button.disabled=false}
 };
 load();return d;
};
