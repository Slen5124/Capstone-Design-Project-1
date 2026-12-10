/* Site punch inspections. Separate from schedule/task completion and photo progress. */
((root)=>{
  'use strict';
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const copy={
    title:['펀치리스트','Punch list'],back:['일정으로 돌아가기','Back to schedule'],add:['점검 항목 등록','Add inspection'],edit:['담당·기한 변경','Change assignee / Due date'],refresh:['새로고침','Refresh'],
    all:['전체','All'],open:['미해결','Open'],correction_required:['보완 필요','Correction required'],in_progress:['조치 중','In progress'],review_pending:['재검토 대기','Awaiting review'],closed:['점검 통과','Passed'],cancelled:['취소','Cancelled'],
    tag:['펀치리스트 반려','Punch list rework'],item:['항목','Item'],location:['위치·구역','Area / Location'],element:['부위','Element'],owner:['담당자','Assignee'],due:['조치 기한','Due date'],
    reason:['점검 사유·보완 내용','Inspection finding / Reason'],action:['조치 내용','Remediation notes'],photos:['사진','Photos'],choose:['선택하세요','Select'],
    save:['저장','Save'],cancel:['닫기','Close'],pass:['O · 점검 통과','O · Pass'],fail:['X · 보완 요청','X · Request correction'],submit:['보완 사진 제출','Submit remediation'],start:['조치 시작','Start remediation'],
    loading:['불러오는 중…','Loading…'],empty:['등록된 점검 항목이 없습니다.','No inspection items.'],filtered:['조건에 맞는 항목이 없습니다.','No matching items.'],select:['점검 항목을 선택하세요.','Select an inspection item.'],
    history:['점검·보완 이력','Inspection / Remediation history'],round:['차 점검','Inspection round'],linked:['연결 작업','Related task'],unlinked:['작업 연결 없음','No related task'],
    note:['전체 주차의 점검·보완 사항입니다. 기존 공정 완료 기록은 유지됩니다.','Inspections and remediation across all weeks. Original task completion is preserved.'],
    reopen:['기존 O도 X로 다시 보완 요청할 수 있습니다.','Previously passed items can be reopened with X.'],photoNote:['사진 최대 6장 · 파일당 20MB','Up to 6 photos · 20MB each'],
    created:['점검 등록','Inspection created'],submitted:['조치 사진 제출','Remediation submitted'],passed:['점검 통과','Inspection passed'],failed:['보완 요청','Correction requested'],reopened:['재보완 요청','Reopened'],started:['조치 시작','Remediation started'],updated:['담당·내용 변경','Details updated'],
    retry:['저장하지 못했습니다. 입력을 유지했으니 다시 시도하세요.','Save failed. Your input is kept; retry when ready.'],reasonRequired:['보완 사유를 입력하세요.','Enter a correction reason.'],photoRequired:['사진을 한 장 이상 선택하세요.','Choose at least one photo.'],ownerRequired:['현장 담당자를 선택하세요.','Choose a field assignee.'],fieldsRequired:['항목명과 위치를 입력하세요.','Enter the item title and location.'],
    photoError:['사진을 불러오지 못했습니다.','Unable to load photo.'],leave:['작성 중인 내용을 닫을까요?','Close this unsaved draft?'],priority:['우선순위','Priority'],normal:['일반','Normal'],high:['높음','High'],inspection:['점검 결과','Inspection result'],mine:['내 보완 항목','My remediation'],
    dueRequired:['보완 조치 기한을 입력하세요.','Enter a correction deadline.'],
    uninspected:['미점검','Not inspected'],totalTasks:['전체 작업','All tasks'],findings:['점검 항목','Findings'],otherFindings:['별도 점검 항목·다른 공정표','Other findings / Schedules'],
    originalTask:['원래 공정 작업','Original schedule task'],plannedDates:['계획 기간','Planned dates'],taskStatus:['공정 상태','Schedule status'],route:['처리 방식','Processing route'],ai:['AI 분석','AI analysis'],field:['현장 증빙','Field evidence'],
    inspectPass:['O · 통과 점검 등록','O · Record passed inspection'],inspectFail:['X · 보완 점검 등록','X · Record correction'],anotherFinding:['추가 점검·보완 항목','Add another finding'],noFinding:['아직 이 작업의 점검 결과가 없습니다.','This task has not been inspected.'],inspectionNotes:['점검 의견','Inspection notes'],
    planned:['예정','Planned'],confirmed:['완료 확인','Completion confirmed'],accepted:['진행 보고 수락','Progress accepted'],rejected:['반려','Rejected'],completion_requested:['완료 확인 요청','Completion requested'],field_confirmation_required:['현장 확인 필요','Field confirmation required'],ai_observing:['AI 관측 대기','Awaiting AI observation'],observation_review_pending:['AI 관측 검토 대기','AI observation review pending'],ai_observation_accepted:['AI 관측 수락','AI observation accepted'],
  };
  const text=(key,language='ko')=>copy[key]?.[language==='en'?1:0]||key;
  const countActionable=items=>items.filter(item=>['correction_required','in_progress'].includes(item.status)).length;
  function checklistRows(tasks,items,{scheduleId}={}){
    const groups=new Map(tasks.map(task=>[task.id,{key:'task:'+task.id,kind:'task',task,items:[],status:'uninspected'}])),standalone=[];
    for(const item of items){
      const group=groups.get(item.task_id);
      if(group&&(!scheduleId||!item.schedule_id||item.schedule_id===scheduleId))group.items.push(item);
      else standalone.push({key:'item:'+item.id,kind:'standalone',task:null,items:[item],status:item.status});
    }
    const priority=['correction_required','in_progress','review_pending','closed'];
    for(const group of groups.values())group.status=priority.find(status=>group.items.some(item=>item.status===status))||'uninspected';
    return [...groups.values(),...standalone];
  }
  function inspectionDraft(task,{scheduleId,outcome='fail'}={}){
    return {kind:'create',body:'',files:[],title:String(task?.task_name||'').slice(0,200),location_text:task?.location_text||'',element:task?.surface_type||'',assignee_id:'',outcome,schedule_id:scheduleId,...(task?{task_id:task.id}:{})};
  }
  function taskCards(items,{language='ko',tasks=[]}={}){
    return items.filter(item=>!['closed','cancelled'].includes(item.status)).map(item=>{
      const task=tasks.find(task=>task.id===item.task_id),name=item.task_name||task?.task_name;
      return '<button type="button" class="punch-todo" data-punch-open="'+esc(item.id)+'"><span class="punch-tag punch-tag--rework">'+text('tag',language)+'</span><strong>'+esc(item.title)+'</strong><span>'+esc(item.location_text)+(item.element?' · '+esc(item.element):'')+'</span><span class="punch-status">'+text(item.status,language)+'</span>'+(item.body?'<span class="punch-todo-reason">'+esc(item.body)+'</span>':'')+(name?'<small>'+esc(name)+(item.original_week?' · W'+esc(item.original_week):'')+'</small>':'')+(item.due_date?'<small>'+text('due',language)+' '+esc(item.due_date)+'</small>':'')+'</button>';
    }).join('');
  }
  function validateDraft(d,language='ko'){
    if((['fail','reopen'].includes(d.kind)||d.kind==='create'&&d.outcome!=='pass')&&!String(d.body||'').trim())throw Error(text('reasonRequired',language));
    if(d.kind==='create'&&(!String(d.title||'').trim()||!String(d.location_text||'').trim()))throw Error(text('fieldsRequired',language));
    if(['create','edit','fail'].includes(d.kind)&&!d.assignee_id)throw Error(text('ownerRequired',language));
    if(['create','submit'].includes(d.kind)&&!d.files?.length)throw Error(text('photoRequired',language));
    if((d.kind==='fail'||d.kind==='create'&&d.outcome!=='pass')&&!d.due_date)throw Error(text('dueRequired',language));
    if(d.kind==='submit'&&!String(d.body||'').trim())throw Error('조치 내용을 입력하세요. Enter remediation notes.');
    if(d.files?.length>6)throw Error(text('photoNote',language));
  }
  class PunchState {
    constructor({api,siteCode,scheduleId=null,tasks=[],tasksComplete=false,uuid=()=>root.crypto.randomUUID(),language='ko'}){
      Object.assign(this,{api,siteCode,scheduleId,uuid,language,items:[],tasks:[],counts:{},members:[],draft:null,generation:0,dead:false,pending:null,busy:false});
      this.tasksReady=false;this.seedTasks=tasksComplete?tasks.map(task=>({...task})):null;
      if(this.seedTasks&&new Set(this.seedTasks.map(task=>task.id)).size!==this.seedTasks.length)throw Error('Duplicate task snapshot.');
      this.controllers=new Set();
    }
    path(suffix=''){return '/sites/'+encodeURIComponent(this.siteCode)+'/punch-items'+suffix;}
    async request(path,options={}){
      const controller=new AbortController();this.controllers.add(controller);
      try{return await this.api.request(path,{...options,signal:controller.signal});}
      catch(error){if([401,403].includes(error.status)){this.items=[];this.tasks=[];this.tasksReady=false;this.seedTasks=null;this.members=[];this.draft=null;this.pending=null;}throw error;}
      finally{this.controllers.delete(controller);}
    }
    async refresh({forceTasks=false}={}){
      if(this.dead)return false;
      const generation=++this.generation;
      let data,identity,rows=[],seen=new Set();
      do{
        data=await this.request(this.path('?limit=500&offset='+rows.length));
        if(this.dead||generation!==this.generation)return false;
        const next=JSON.stringify([data.user_id,data.role,this.siteCode]);
        if(!data.user_id||!['hq','field'].includes(data.role)||(identity&&identity!==next)||(this.identity&&this.identity!==next)){
          this.items=[];this.tasks=[];this.tasksReady=false;this.seedTasks=null;this.members=[];this.draft=null;this.pending=null;throw Object.assign(Error('로그인 계정이 바뀌었습니다. Reload after an account change.'),{identityChanged:true});
        }
        identity=next;
        if(!Array.isArray(data.items)||data.items.length>500||data.has_more&&!data.items.length)throw Error('점검 목록이 변경되었습니다. 다시 불러오세요.');
        for(const item of data.items){if(!item.id||seen.has(item.id))throw Error('점검 목록이 변경되었습니다. 다시 불러오세요.');seen.add(item.id);rows.push(item);}
      }while(data.has_more);
      let tasks=this.tasksReady?this.tasks:this.seedTasks||[];
      if(this.scheduleId&&(forceTasks||!this.tasksReady&&!this.seedTasks)){
        tasks=[];
        const known=new Set();
        while(true){
          const page=await this.request('/sites/'+encodeURIComponent(this.siteCode)+'/schedules/'+encodeURIComponent(this.scheduleId)+'/tasks?limit=500&offset='+tasks.length);
          if(this.dead||generation!==this.generation)return false;
          if(!Array.isArray(page.items)||page.items.length>500)throw Error('전체 작업 목록이 변경되었습니다. Task list changed.');
          for(const task of page.items){if(!task.id||known.has(task.id))throw Error('전체 작업 목록이 변경되었습니다. Task list changed.');known.add(task.id);tasks.push(task);}
          if(page.items.length<500)break;
        }
        // Task pages do not carry identity. Recheck after paging before revealing names.
        const checked=await this.request(this.path('?limit=1&offset=0'));
        if(this.dead||generation!==this.generation)return false;
        if(JSON.stringify([checked.user_id,checked.role,this.siteCode])!==identity){this.items=[];this.tasks=[];this.tasksReady=false;this.seedTasks=null;this.members=[];this.draft=null;this.pending=null;throw Object.assign(Error('로그인 계정이 바뀌었습니다. Reload after an account change.'),{identityChanged:true});}
      }
      this.identity=identity;this.role=data.role;this.userId=data.user_id;this.items=rows;this.tasks=tasks;this.tasksReady=true;this.seedTasks=null;this.counts=data.counts||{};return true;
    }
    async loadMembers(){const data=await this.request(this.path('/members'));if(!this.dead)this.members=data.items||[];return this.members;}
    async detail(id){const generation=this.generation,data=await this.request(this.path('/'+encodeURIComponent(id)));return !this.dead&&generation===this.generation?data:null;}
    addFiles(files){
      if(!this.draft||this.busy)return;
      const incoming=[...files];if((this.draft.files?.length||0)+incoming.length>6)throw Error(text('photoNote'));
      for(const file of incoming)if(!/\.(jpe?g|png|webp)$/i.test(file.name)||!file.size||file.size>20*1024*1024)throw Error('JPEG / PNG / WebP · 20MB 이하의 사진을 선택하세요.');
      this.draft.files||=[];this.draft.files.push(...incoming.map(file=>({file,id:this.uuid(),uploaded:false})));
    }
    async save(){
      if(this.busy||this.dead)return null;
      const d=this.draft;validateDraft(d,typeof this.language==='function'?this.language():this.language);this.busy=true;
      const generation=this.generation,ensure=()=>{if(this.dead||generation!==this.generation)throw Object.assign(Error('Obsolete punch response.'),{stale:true});};
      try{
        for(const file of d.files||[]){ensure();if(file.uploaded)continue;const result=await this.api.upload(this.siteCode,file.file,{id:file.id,purpose:'photo'});ensure();if(String(result.id)!==file.id)throw Error('Uploaded photo reference does not match.');file.uploaded=true;}
        const base={body:String(d.body||'').trim()},fileIds=(d.files||[]).map(file=>file.id);
        let suffix='',method='POST',body;
        if(d.kind==='create')body={...base,title:d.title.trim(),location_text:d.location_text.trim(),element:d.element||'',assignee_id:d.assignee_id,due_date:d.due_date||null,priority:d.priority||'normal',photo_file_ids:fileIds,outcome:d.outcome||'fail',...(d.task_id?{task_id:d.task_id,schedule_id:d.schedule_id}:{})};
        else{
          body={...base,expected_version:d.item.version};suffix='/'+encodeURIComponent(d.item.id);
          if(d.kind==='edit'){method='PATCH';body={expected_version:d.item.version,assignee_id:d.assignee_id,due_date:d.due_date||null};}
          else if(d.kind==='submit'){suffix+='/submissions';body.photo_file_ids=fileIds;}
          else if(d.kind==='start'){suffix+='/actions';body.action='start';}
          else{suffix+='/reviews';body.outcome=d.kind==='pass'?'pass':'fail';if(d.kind==='fail'){body.assignee_id=d.assignee_id;body.due_date=d.due_date||null;}if(d.item.status==='review_pending')body.target_submission_id=d.item.latest_submission_id;}
        }
        const signature=JSON.stringify({suffix,body});if(this.pending?.signature!==signature)this.pending={signature,id:this.uuid()};
        ensure();const result=await this.request(this.path(suffix),{method,body:{id:this.pending.id,...body}});ensure();this.pending=null;this.draft=null;return result;
      }finally{this.busy=false;}
    }
    destroy(){this.dead=true;this.generation++;for(const controller of this.controllers)controller.abort();this.controllers.clear();this.items=[];this.tasks=[];this.tasksReady=false;this.seedTasks=null;this.members=[];this.draft=null;this.pending=null;}
  }
  function mount(options){
    const {container,api,siteCode,tasks=[],onChange=()=>{},onBack=()=>{}}=options;
    if(!container||!api||!siteCode)throw Error('Punch list container, API and site are required.');
    const language=()=>typeof options.language==='function'?options.language():options.language||root.AlohaI18n?.locale?.()||'ko',t=key=>text(key,language()),state=new PunchState({api,siteCode,scheduleId:options.scheduleId,tasks,tasksComplete:options.tasksComplete===true,language});
    let selected=null,detail=null,selectedTask=null,detailTurn=0,selectionTurn=0,stopped=false,timer=null,filter={status:'all',location:'',element:''},urls=[],dialog=null,opening=false,photoDialog=null;
    const doc=container.ownerDocument||root.document,$=selector=>container.querySelector(selector);
    const clearPhotos=()=>{for(const url of urls)root.URL.revokeObjectURL(url);urls=[];photoDialog?.close();photoDialog?.remove();photoDialog=null;};
    container.classList.add('punch-root');container.dataset.noTranslate='true';
    const error=error=>{const node=$('[data-punch-error]');if(node)node.textContent=error?.name==='AbortError'?'':error?.message||String(error||'');};
    function shell(){
      container.innerHTML='<header class="punch-heading"><div><h2>'+t('title')+'</h2><p>'+t('note')+'</p></div><div class="punch-tools"><button type="button" data-punch-action="back">'+t('back')+'</button><button type="button" data-punch-action="refresh">'+t('refresh')+'</button><button type="button" data-punch-action="create" hidden>'+t('add')+'</button></div></header><p class="punch-error" data-punch-error role="alert"></p><div class="punch-counts" data-punch-counts></div><div class="punch-filters"><label>'+t('item')+'<select data-punch-filter="status">'+['all','uninspected','open','correction_required','in_progress','review_pending','closed','cancelled'].map(value=>'<option value="'+value+'"'+(value===filter.status?' selected':'')+'>'+t(value)+'</option>').join('')+'</select></label><label>'+t('location')+'<input data-punch-filter="location" type="search" value="'+esc(filter.location)+'"></label><label>'+t('element')+'<input data-punch-filter="element" type="search" value="'+esc(filter.element)+'"></label></div><div class="punch-layout"><div class="punch-list" data-punch-list></div><section class="punch-detail" data-punch-detail><p>'+t('select')+'</p></section></div>';
    }
    const statusTag=status=>'<span class="punch-status'+(['correction_required','in_progress'].includes(status)?' punch-status--rework':status==='uninspected'?' punch-status--uninspected':'')+'">'+t(status)+'</span>';
    const itemButton=item=>'<button type="button" class="punch-list-item punch-finding-item'+(item.id===selected?' is-selected':'')+'" data-punch-select="'+esc(item.id)+'" aria-pressed="'+(item.id===selected)+'"><span class="punch-number">#'+esc(item.number)+'</span><strong>'+esc(item.title)+'</strong><span>'+esc(item.location_text)+(item.element?' · '+esc(item.element):'')+'</span>'+statusTag(item.status)+'</button>';
    function visibleRow(row){
      const statusMatch=filter.status==='all'||(filter.status==='uninspected'?row.status==='uninspected':filter.status==='open'?row.items.some(item=>!['closed','cancelled'].includes(item.status)):row.items.some(item=>item.status===filter.status));
      const location=[row.task?.location_text||'',...row.items.map(item=>item.location_text||'')].join(' ').toLocaleLowerCase();
      const element=[row.task?.surface_type||'',...row.items.map(item=>item.element||'')].join(' ').toLocaleLowerCase();
      return statusMatch&&location.includes(filter.location.toLocaleLowerCase())&&element.includes(filter.element.toLocaleLowerCase());
    }
    function render(){
      if(stopped)return;const c=state.counts,projected=checklistRows(state.tasks,state.items,{scheduleId:state.scheduleId});
      $('[data-punch-counts]').innerHTML='<span>'+t('totalTasks')+' <strong>'+state.tasks.length+'</strong></span><span>'+t('uninspected')+' <strong>'+projected.filter(row=>row.kind==='task'&&row.status==='uninspected').length+'</strong></span>'+['correction_required','in_progress','review_pending','closed'].map(key=>'<span>'+t(key)+' <strong>'+esc(c[key]||0)+'</strong></span>').join('');
      $('[data-punch-action="create"]').hidden=state.role!=='hq';
      const rows=projected.filter(visibleRow);let hasOtherHeading=false;
      $('[data-punch-list]').innerHTML=rows.length?rows.map(row=>{
        if(row.kind==='standalone'){const heading=hasOtherHeading?'':'<h4 class="punch-other-heading">'+t('otherFindings')+'</h4>';hasOtherHeading=true;return heading+itemButton(row.items[0]);}
        const task=row.task,key='task:'+task.id;
        return '<section class="punch-task-group"><button type="button" class="punch-list-item punch-task-item'+(selected===key?' is-selected':'')+'" data-punch-task="'+esc(task.id)+'" aria-pressed="'+(selected===key)+'"><span class="punch-number">'+t('originalTask')+' · ID '+esc(task.source_task_id||'—')+'</span><strong>'+esc(task.task_name)+'</strong>'+statusTag(row.status)+(row.items.length?'<small>'+t('findings')+' '+row.items.length+'</small>':'')+'</button>'+(row.items.length?'<div class="punch-linked-findings">'+row.items.map(itemButton).join('')+'</div>':'')+'</section>';
      }).join(''):'<p class="punch-empty">'+t(projected.length?'filtered':'empty')+'</p>';
    }
    function selectTask(id){
      const task=state.tasks.find(task=>task.id===id);if(!task)return;
      selectionTurn++;detailTurn++;selected='task:'+id;selectedTask=task;detail=null;clearPhotos();error('');render();renderTaskDetail();
    }
    function renderTaskDetail(){
      if(!selectedTask)return;
      const task=selectedTask,group=checklistRows([task],state.items,{scheduleId:state.scheduleId}).find(row=>row.kind==='task');
      $('[data-punch-detail]').innerHTML='<header><span class="punch-number">'+t('originalTask')+' · ID '+esc(task.source_task_id||'—')+'</span><h3>'+esc(task.task_name)+'</h3>'+statusTag(group.status)+'</header><dl><dt>'+t('plannedDates')+'</dt><dd>'+esc(task.planned_start||task.start||'—')+' – '+esc(task.planned_finish||task.finish||'—')+'</dd><dt>'+t('route')+'</dt><dd>'+t(task.processing_route==='ai'?'ai':'field')+'</dd><dt>'+t('taskStatus')+'</dt><dd>'+esc(t(task.status))+'</dd></dl>'+(state.role==='hq'?'<div class="punch-detail-actions"><button type="button" data-punch-action="inspect-pass">'+t('inspectPass')+'</button><button type="button" class="punch-danger" data-punch-action="inspect-fail">'+t('inspectFail')+'</button></div>':'')+'<p class="punch-hint">'+t('note')+'</p><h4>'+t('findings')+'</h4>'+(group.items.length?'<div class="punch-task-findings">'+group.items.map(itemButton).join('')+'</div>':'<p>'+t('noFinding')+'</p>');
    }
    async function select(id){
      if(String(id).startsWith('task:')){selectTask(String(id).slice(5));return;}
      selectedTask=null;
      const turn=++selectionTurn;if(selected!==id){detailTurn++;detail=null;clearPhotos();$('[data-punch-detail]').textContent=t('loading');}selected=id;render();error('');
      try{const value=await state.detail(id);if(stopped||turn!==selectionTurn||!value)return;const next=value.item||value;if(JSON.stringify(detail)!==JSON.stringify(next)){detail=next;renderDetail();}}catch(e){if(!stopped&&turn===selectionTurn)error(e);}
    }
    function renderDetail(){
      if(!detail)return;detailTurn++;clearPhotos();const item=detail,task=state.tasks.find(task=>task.id===item.task_id)||tasks.find(task=>task.id===item.task_id);
      const events=item.events||[],canManage=item.can_manage===true&&state.role==='hq';
      $('[data-punch-detail]').innerHTML='<header><span class="punch-number">#'+esc(item.number)+' · '+esc(item.round)+' '+t('round')+'</span><h3>'+esc(item.title)+'</h3><span class="punch-status'+(['correction_required','in_progress'].includes(item.status)?' punch-status--rework':'')+'">'+t(item.status)+'</span></header><dl><dt>'+t('location')+'</dt><dd>'+esc(item.location_text)+(item.element?' · '+esc(item.element):'')+'</dd><dt>'+t('owner')+'</dt><dd>'+esc(item.assignee_name||'—')+'</dd><dt>'+t('due')+'</dt><dd>'+esc(item.due_date||'—')+'</dd><dt>'+t('linked')+'</dt><dd>'+esc(item.task_name||task?.task_name||t('unlinked'))+'</dd></dl><div class="punch-detail-actions">'+(canManage&&item.status!=='cancelled'?'<button type="button" data-punch-action="edit">'+t('edit')+'</button>':'')+(canManage&&item.status!=='cancelled'?'<button type="button" class="punch-danger" data-punch-action="fail">'+t('fail')+'</button>':'')+(canManage&&item.can_review&&item.status==='review_pending'?'<button type="button" data-punch-action="pass">'+t('pass')+'</button>':'')+(item.can_submit&&state.role==='field'?'<button type="button" data-punch-action="submit">'+t('submit')+'</button>':'')+'</div><p class="punch-hint">'+t('reopen')+'</p><h4>'+t('history')+'</h4><ol class="punch-history">'+events.map((event,index)=>'<li><header><strong>'+esc(t(event.event_type))+'</strong><span>'+esc(event.actor_name)+' · '+esc(String(event.created_at||'').replace('T',' ').slice(0,16))+'</span></header><p>'+esc(event.body)+'</p><div class="punch-photo-grid">'+(event.photo_files||[]).map(photo=>'<button type="button" class="punch-photo" data-punch-photo="'+esc(photo.id)+'" data-punch-photo-index="'+index+'"><img alt="'+esc(t('photos'))+'" loading="lazy"><span>'+t('loading')+'</span></button>').join('')+'</div></li>').join('')+'</ol>';
      loadPhotos(detailTurn);
    }
    async function loadPhotos(turn){
      const nodes=[...container.querySelectorAll('[data-punch-photo]')];
      // Small batches keep a long inspection history from starving task/photo requests.
      for(let offset=0;offset<nodes.length&&!stopped&&turn===detailTurn;offset+=3){
        await Promise.all(nodes.slice(offset,offset+3).map(async node=>{try{const blob=await photoFile(node.dataset.punchPhoto,true);if(stopped||turn!==detailTurn)return;const url=root.URL.createObjectURL(blob);urls.push(url);node.querySelector('img').src=url;node.querySelector('span').remove();}catch{if(!stopped&&turn===detailTurn)node.querySelector('span').textContent=t('photoError');}}));
      }
    }
    async function photoFile(id,preview){const controller=new AbortController();state.controllers.add(controller);try{return await api.file(siteCode,id,{preview,signal:controller.signal});}finally{state.controllers.delete(controller);}}
    async function openPhoto(id){
      if(photoDialog)return;const panel=doc.createElement('dialog');panel.className='punch-dialog punch-photo-dialog';
      panel.innerHTML='<button type="button">'+t('cancel')+'</button><p>'+t('loading')+'</p><img alt="'+esc(t('photos'))+'">';
      photoDialog=panel;container.append(panel);panel.showModal();let url;
      const cleanup=()=>{if(url)root.URL.revokeObjectURL(url);panel.remove();if(photoDialog===panel)photoDialog=null;};
      panel.addEventListener('close',cleanup,{once:true});panel.querySelector('button').onclick=()=>panel.close();
      try{const blob=await photoFile(id,false);if(stopped||photoDialog!==panel)return;url=root.URL.createObjectURL(blob);panel.querySelector('img').src=url;panel.querySelector('p').remove();}catch{if(!stopped&&photoDialog===panel)panel.querySelector('p').textContent=t('photoError');}
    }
    function fields(d){
      const input=(name,label,value='',type='text',required=false)=>'<label>'+label+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'"'+(required?' required':'')+'></label>';
      let html='';
      if(d.kind==='create')html+=input('title',t('item'),d.title,'text',true)+input('location_text',t('location'),d.location_text,'text',true)+input('element',t('element'),d.element)+'<label>'+t('linked')+'<select name="task_id"><option value="">'+t('unlinked')+'</option>'+state.tasks.map(task=>'<option value="'+esc(task.id)+'"'+(task.id===d.task_id?' selected':'')+'>'+esc(task.source_task_id||'')+' · '+esc(task.task_name)+'</option>').join('')+'</select></label><label>'+t('owner')+'<select name="assignee_id" required><option value="">'+t('choose')+'</option>'+state.members.map(member=>'<option value="'+esc(member.id)+'">'+esc(member.display_name)+'</option>').join('')+'</select></label>'+input('due_date',t('due'),'','date',d.outcome!=='pass')+'<label>'+t('inspection')+'<select name="outcome"><option value="fail"'+(d.outcome==='fail'?' selected':'')+'>'+t('fail')+'</option><option value="pass"'+(d.outcome==='pass'?' selected':'')+'>'+t('pass')+'</option></select></label>';
      else html+='<p>'+esc(d.item.title)+' · '+esc(d.item.location_text)+'</p><p>'+t('owner')+': '+esc(d.item.assignee_name||'—')+' · '+t('due')+': '+esc(d.item.due_date||'—')+'</p>';
      if(['edit','fail'].includes(d.kind)){
        html+='<label>'+t('owner')+'<select name="assignee_id" required>'+state.members.map(member=>'<option value="'+esc(member.id)+'"'+(member.id===d.assignee_id?' selected':'')+'>'+esc(member.display_name)+'</option>').join('')+'</select></label>'+input('due_date',t('due'),d.due_date,'date',d.kind==='fail');
        if(d.kind==='edit')return html;
      }
      html+='<label>'+(d.kind==='submit'?t('action'):d.kind==='create'&&d.outcome==='pass'?t('inspectionNotes'):t('reason'))+'<textarea name="body" maxlength="4000"'+(d.kind==='pass'||d.kind==='create'&&d.outcome==='pass'?'':' required')+'>'+esc(d.body)+'</textarea></label>';
      if(['create','submit'].includes(d.kind))html+='<label>'+t('photos')+'<input name="photos" type="file" accept="image/jpeg,image/png,image/webp" multiple></label><small>'+t('photoNote')+'</small><ul data-punch-files></ul>';
      return html;
    }
    async function openDraft(kind,initial={}){
      if(state.busy||dialog||opening)return;opening=true;
      try{
        if(['create','edit','fail'].includes(kind)){if(state.role!=='hq')return;await state.loadMembers();if(stopped)return;}
        else if(!detail)return;
        const d=state.draft=kind==='create'?inspectionDraft(initial.task||selectedTask,{scheduleId:options.scheduleId,outcome:initial.outcome||'fail'}):{kind,item:detail,body:'',files:[],...(['edit','fail'].includes(kind)?{assignee_id:detail.assignee_id,due_date:detail.due_date||''}:{})};
        dialog=doc.createElement('dialog');dialog.className='punch-dialog';dialog.dataset.noTranslate='true';
        dialog.innerHTML='<form><header><h3>'+t(kind==='create'?'add':kind==='submit'?'submit':kind)+'</h3></header><div class="punch-form-fields">'+fields(d)+'</div><p class="punch-error" data-punch-form-error role="alert"></p><footer><button type="button" data-punch-dismiss>'+t('cancel')+'</button><button type="submit">'+t('save')+'</button></footer></form>';
        container.append(dialog);dialog.addEventListener('cancel',event=>{event.preventDefault();closeDraft();});dialog.querySelector('[data-punch-dismiss]').onclick=closeDraft;
        const form=dialog.querySelector('form');form.addEventListener('input',capture);form.addEventListener('change',event=>{
          if(event.target.name==='photos')try{state.addFiles(event.target.files);event.target.value='';renderFiles();}catch(e){dialog.querySelector('[data-punch-form-error]').textContent=e.message;}
          else{capture();if(state.draft?.kind==='create'){form.elements.due_date.required=state.draft.outcome!=='pass';form.elements.body.required=state.draft.outcome!=='pass';}}
        });
        form.onsubmit=async event=>{
          event.preventDefault();capture();const node=dialog;node.querySelector('[data-punch-form-error]').textContent='';
          node.querySelectorAll('button,input,textarea,select').forEach(el=>el.disabled=true);
          try{const result=await state.save();if(stopped||!result)return;node.close();node.remove();dialog=null;await refresh();const item=result.item||result;await select(item.id||selected);onChange();}
          catch(e){if(!stopped&&dialog===node){node.querySelector('[data-punch-form-error]').textContent=e.message||t('retry');node.querySelectorAll('button,input,textarea,select').forEach(el=>el.disabled=false);}}
        };
        dialog.showModal();dialog.querySelector('input,textarea,select')?.focus();
      }catch(e){error(e);}finally{opening=false;}
    }
    function capture(){if(!dialog||!state.draft||state.busy)return;for(const node of dialog.querySelectorAll('[name]:not([type="file"])'))state.draft[node.name]=node.value;}
    function renderFiles(){const box=dialog?.querySelector('[data-punch-files]');if(!box)return;box.innerHTML=(state.draft?.files||[]).map((entry,index)=>'<li>'+esc(entry.file.name)+' <button type="button" data-punch-remove="'+index+'" aria-label="'+esc(t('cancel'))+'">×</button></li>').join('');box.querySelectorAll('[data-punch-remove]').forEach(button=>button.onclick=()=>{if(!state.busy){state.draft.files.splice(Number(button.dataset.punchRemove),1);renderFiles();}});}
    function closeDraft(){if(state.busy)return;dialog?.close();dialog?.remove();dialog=null;state.draft=null;state.pending=null;}
    async function refresh({forceTasks=false}={}){
      if(stopped||state.busy||dialog)return false;
      try{const result=await state.refresh({forceTasks});if(!result||stopped)return false;render();error('');if(selected)await select(selected);return true;}catch(e){if(!stopped){error(e);if(e.identityChanged||[401,403].includes(e.status)){render();clearPhotos();$('[data-punch-detail]').replaceChildren();}}return false;}
    }
    async function click(event){
      const photo=event.target.closest('[data-punch-photo]');if(photo){await openPhoto(photo.dataset.punchPhoto);return;}
      const task=event.target.closest('[data-punch-task]');if(task){selectTask(task.dataset.punchTask);return;}
      const row=event.target.closest('[data-punch-select]');if(row){await select(row.dataset.punchSelect);return;}
      const button=event.target.closest('[data-punch-action]');if(!button)return;
      const action=button.dataset.punchAction;if(action==='back'){onBack();return;}if(action==='refresh'){await refresh({forceTasks:true});return;}if(action==='inspect-pass'||action==='inspect-fail'){await openDraft('create',{task:selectedTask,outcome:action==='inspect-pass'?'pass':'fail'});return;}await openDraft(action);
    }
    function change(event){const key=event.target.dataset.punchFilter;if(key){filter[key]=event.target.value;render();}}
    function languageChanged(){if(dialog)return;shell();render();if(detail)renderDetail();else if(selectedTask)renderTaskDetail();}
    container.addEventListener('click',click);container.addEventListener('input',change);doc.addEventListener('aloha:language-changed',languageChanged);
    shell();const ready=refresh();
    const poll=()=>{timer=root.setTimeout(async()=>{if(!stopped&&!doc.hidden)await refresh();if(!stopped)poll();},15000);};poll();
    return {state,ready,refresh,open:select,hasDraft:()=>!!state.draft,destroy(){stopped=true;detailTurn++;selectionTurn++;root.clearTimeout(timer);state.destroy();clearPhotos();dialog?.close();dialog?.remove();container.removeEventListener('click',click);container.removeEventListener('input',change);doc.removeEventListener('aloha:language-changed',languageChanged);container.replaceChildren();container.classList.remove('punch-root');}};
  }
  const api={PunchState,mount,taskCards,countActionable,validateDraft,text,checklistRows,inspectionDraft};
  if(typeof module!=='undefined')module.exports=api;else root.AlohaPunch=api;
})(typeof window==='undefined'?globalThis:window);
