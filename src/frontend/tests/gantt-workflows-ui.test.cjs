const test=require('node:test'),assert=require('node:assert/strict');
const W=require('../dist/gantt-workflows.js');
const ProjectAPI=require('../dist/project-api.js');
const completed={row_key:'r1',existing_task_id:'task-1',source_task_id:'1',display_order:0,task_name:'Wall',start:'2025-10-01',finish:'2025-10-03',surface_type:'wall',processing_route:'ai',category_codes:['wall'],location_ids:['loc-1'],predecessor_row_key:null,successor_row_key:null,protected_state:'completed',actual_start:'2025-10-01',plan_state:'active',secret:'ignored'};
test('revision payload preserves explicit mapping and strips readonly metadata without mutation',()=>{
 const before=JSON.stringify(completed),row=W.rowPayload(completed);
 assert.equal(row.existing_task_id,'task-1');assert.equal(row.row_key,'r1');assert.ok(!('protected_state' in row));assert.ok(!('actual_start' in row));assert.ok(!('secret' in row));assert.equal(JSON.stringify(completed),before);
});

test('new automatic task payload omits empty category hints but preserves explicit tags',()=>{
 const added={...completed,row_key:'new-row',existing_task_id:null,processing_route:'auto',surface_type:null,category_codes:[]};
 const before=JSON.stringify(added),payload=W.rowPayload(added);
 assert.equal(payload.processing_route,'auto');assert.equal(payload.existing_task_id,null);
 assert.ok(!Object.hasOwn(payload,'category_codes'),'an empty UI multi-select must not become an explicit category conflict');
 assert.equal(JSON.stringify(added),before);
 const tagged=W.rowPayload({...added,surface_type:'wall',category_codes:['wall']});
 assert.deepEqual(tagged.category_codes,['wall']);assert.equal(tagged.surface_type,'wall');
 assert.notEqual(tagged.category_codes,added.category_codes);
});

test('existing and manually classified rows retain their explicit category payload',()=>{
 const existing=W.rowPayload({...completed,processing_route:'field',category_codes:[]});
 assert.equal(existing.processing_route,'field');assert.deepEqual(existing.category_codes,[]);
 const manualNew=W.rowPayload({...completed,existing_task_id:null,processing_route:'field',category_codes:[]});
 assert.equal(manualNew.processing_route,'field');assert.deepEqual(manualNew.category_codes,[]);
});

test('automatic verification option is offered only for new tasks',()=>{
 const getRoute=html=>html.match(/<select data-key="processing_route"[^>]*>(.*?)<\/select>/s)?.[1];
 const added={...completed,existing_task_id:null,processing_route:'auto',category_codes:[],protected_state:'planned'};
 assert.match(getRoute(W.editorRows([added],{existingRows:[completed]})),/<option value="auto" selected>자동 분류<\/option>/);
 assert.doesNotMatch(getRoute(W.editorRows([completed],{existingRows:[completed]})),/value="auto"/);
});

test('mapping an automatic draft row to an existing task keeps that task verification method',()=>{
 const mapped={...completed,processing_route:'auto'};
 const html=W.editorRows([mapped],{existingRows:[completed]});
 const route=html.match(/<select data-key="processing_route"[^>]*>(.*?)<\/select>/s)?.[1];
 assert.match(route,/<option value="ai" selected>/);assert.doesNotMatch(route,/value="auto"/);
});

test('actual add-row action defaults to automatic classification and sends an inferable payload',()=>{
 const fs=require('node:fs'),vm=require('node:vm'),source=fs.readFileSync(require.resolve('../dist/gantt-workflows.js'),'utf8');
 const binding=source.split(/\r?\n/).find(line=>line.includes("form.querySelector('#revision-add').onclick="));
 assert.ok(binding);const button={},draft={rows:[completed]},previewBox={innerHTML:'previous'},freeze={disabled:false};
 const env={form:{querySelector:selector=>{assert.equal(selector,'#revision-add');return button;}},root:{crypto:{randomUUID:()=> 'new-row'}},draft,read(){},renderRows(){},preview:{},previewBox,freeze};
 vm.runInNewContext(binding,env);button.onclick();
 assert.equal(draft.rows.length,2);const added=draft.rows[1];assert.equal(added.processing_route,'auto');
 assert.deepEqual(Array.from(added.category_codes),[]);assert.equal(added.existing_task_id,null);
 const payload=W.rowPayload(added);assert.equal(payload.processing_route,'auto');assert.ok(!Object.hasOwn(payload,'category_codes'));
 assert.equal(freeze.disabled,true);assert.equal(previewBox.innerHTML,'');
});
test('completed semantics and in progress scope are readonly while display identity stays editable',()=>{
 const html=W.editorRows([completed],{locations:[{id:'loc-1',name:'Room'}]});
 assert.match(html,/data-key="source_task_id"/);assert.match(html,/data-key="task_name"[^>]*disabled/);assert.match(html,/data-key="finish"[^>]*disabled/);
 const ongoing=W.editorRows([{...completed,protected_state:'in_progress'}],{locations:[]});
 assert.match(ongoing,/data-key="task_name"[^>]*disabled/);assert.doesNotMatch(ongoing,/data-key="finish"[^>]*disabled/);
});
test('case explanation and HQ decisions are role distinct and escape hostile source content',()=>{
 const item={id:'case',case_version:1,state:'awaiting_explanation',reason:'<img src=x onerror=alert(1)>',classification:'unplanned',evidence:{photo_file_id:'file',observation_date:'2025-10-03'},history:[]};
 const field=W.caseHTML(item,{actor:'field',tasks:[],revisions:[]});assert.match(field,/case-explanation/);assert.doesNotMatch(field,/case-decision/);assert.ok(!field.includes('<img src=x'));assert.match(field,/&lt;img/);
 const hq=W.caseHTML(item,{actor:'hq',tasks:[],revisions:[]});assert.match(hq,/case-decision/);assert.doesNotMatch(hq,/case-explanation/);
});
test('only applied revisions with explicit applied event identity can link an exception',()=>{
 const item={id:'case',state:'awaiting_hq',evidence:{},history:[]};
 const html=W.caseHTML(item,{actor:'hq',tasks:[],revisions:[{id:'propose-1',status:'proposed'},{id:'propose-2',status:'applied',applied_event_id:'22222222-2222-4222-8222-222222222222'}]});
 assert.match(html,/value="22222222-2222-4222-8222-222222222222"/);assert.ok(!html.includes('value="propose-1"'));assert.ok(!html.includes('value="propose-2"'));
});
test('preview reports blockers and does not expose apply for field or unresolved review',()=>{
 const item={id:'rev',status:'proposed',preview:{can_apply:false,conflicts:[{code:'completed_change',message:'<blocked>'}],diff:[]}};
 const html=W.revisionHTML(item,{actor:'hq'});assert.match(html,/&lt;blocked&gt;/);assert.doesNotMatch(html,/id="revision-apply"/);
 assert.match(html,/\.gantt-flow \[hidden\]\{display:none!important\}/);
 assert.doesNotMatch(W.revisionHTML({...item,preview:{can_apply:true,diff:[],conflicts:[]}},{actor:'field'}),/id="revision-apply"/);
 assert.match(W.revisionHTML({...item,preview:{can_apply:true,diff:[],conflicts:[]}},{actor:'hq'}),/id="revision-apply"/);
});
test('new API methods use same scoped authenticated transport and preserve 409 without retries',async()=>{
 const calls=[],api=new ProjectAPI({baseUrl:'https://aloha.test',token:'x',fetcher:async(url,options)=>{calls.push({url,options});return{ok:true,json:async()=>({items:[]})}}});
 await api.unplannedWork('las-vegas','schedule');await api.explainUnplannedWork('las-vegas','schedule','case',{id:'a'});await api.ganttRevisionState('las-vegas','schedule');await api.previewGanttRevision('las-vegas','schedule',{base_digest:'digest',rows:[]});
 assert.match(calls[0].url,/\/sites\/las-vegas\/schedules\/schedule\/unplanned-work$/);assert.match(calls[1].url,/\/unplanned-work\/case\/explanations$/);assert.equal(calls[1].options.method,'POST');assert.match(calls[2].url,/\/gantt-revisions\/state$/);assert.match(calls[3].url,/\/gantt-revisions\/preview$/);
});

test('server capabilities remove disallowed decision controls',()=>{
 const item={id:'case',state:'awaiting_hq',can_explain:false,can_decide:true,allowed_decisions:['dismiss'],evidence:{},history:[]};
 const html=W.caseHTML(item,{actor:'hq'});assert.ok(!html.includes('value="early_start"'));assert.ok(!html.includes('value="link_revision"'));assert.ok(html.includes('value="dismiss"'));
 assert.doesNotMatch(W.caseHTML(item,{actor:'field'}),/case-explanation/);
});

test('API 409 is exposed once and is never retried automatically',async()=>{
 let calls=0;const api=new ProjectAPI({baseUrl:'https://aloha.test',token:'x',fetcher:async()=>{calls++;return{ok:false,status:409,json:async()=>({detail:'Base changed'})}}});
 await assert.rejects(api.applyGanttRevision('site','schedule','revision',{id:'apply',expected_revision:1}),e=>e.status===409);
 assert.equal(calls,1);
});

function mockDialogs(){
 const dialogs=[];
 globalThis.DemoUI={dialog(title,html,options){
  const content={innerHTML:html},error={textContent:''},box={innerHTML:''},apply={disabled:false,hidden:false},recompare={};
  const d={content,error,box,apply,el:{isConnected:true,querySelector(selector){if(selector==='.dialog-content')return content;if(selector==='[role=alert]')return error;if(selector==='.gantt-flow')return box;if(selector==='#revision-apply')return content.innerHTML.includes('id="revision-apply"')?apply:null;if(selector==='#revision-recompare')return recompare;throw Error('Unexpected selector '+selector);},querySelectorAll(){return[]}},close(){d.el.isConnected=false;options?.onClose?.();}};
  dialogs.push(d);return d;
 }};return dialogs;
}

test('late case responses cannot paint a changed identity or site',async()=>{
 let resolve;const dialogs=mockDialogs(),api={unplannedWork:()=>new Promise(r=>resolve=r)};
 const context={api,site:{code:'site'},schedule:'schedule',ready:true};globalThis.AWSChatContext=()=>context;
 const flow=W.create({api,session:{schedule_id:'schedule'},site:{code:'site',role:'field'},actor:'field'}),pending=flow.queue();
 context.site={code:'other'};resolve({items:[{id:'secret',reason:'Private site data'}],summary:{total_open:1}});await pending;
 assert.equal(dialogs[0].box.innerHTML,'');
 delete globalThis.AWSChatContext;delete globalThis.DemoUI;
});

test('repeated apply clicks are deduplicated and conflict keeps explicit recompare path',async()=>{
 let reject,calls=0;const dialogs=mockDialogs(),api={ganttRevisionState:async()=>({base_digest:'digest',revision:3,rows:[],locations:[]}),ganttRevision:async()=>({id:'rev',status:'proposed',base_digest:'digest',base_revision:3,preview:{can_apply:true,diff:[],conflicts:[]},rows:[]}),applyGanttRevision:()=>{calls++;return new Promise((_,r)=>reject=r)}};
 globalThis.AWSChatContext=()=>({api,site:{code:'site'},schedule:'schedule',ready:true});
 const flow=W.create({api,session:{schedule_id:'schedule'},site:{code:'site',role:'hq'},actor:'hq'});await flow.openRevision('rev');
 const d=dialogs[0],first=d.apply.onclick();await d.apply.onclick();assert.equal(calls,1);
 const error=Error('Base changed');error.status=409;reject(error);await first;
 assert.match(d.error.textContent,/기준 간트/);assert.equal(d.apply.hidden,true);assert.match(d.content.innerHTML,/revision-recompare/);
 delete globalThis.AWSChatContext;delete globalThis.DemoUI;
});

test('unready migration is a bounded workflow message without breaking existing requests',async()=>{
 const dialogs=mockDialogs(),error=Error('Not ready');error.status=503;
 const api={unplannedWork:async()=>{throw error}};globalThis.AWSChatContext=()=>({api,site:{code:'site'},schedule:'schedule',ready:true});
 await W.create({api,session:{schedule_id:'schedule'},site:{code:'site',role:'hq'},actor:'hq'}).queue();
 assert.match(dialogs[0].error.textContent,/서버 준비/);
 delete globalThis.AWSChatContext;delete globalThis.DemoUI;
});

function noticeFixture(role,api){
 const fs=require('node:fs'),vm=require('node:vm'),sections=[],timers=new Map(),events=new Map();let serial=0;
 const anchor={isConnected:true,insertAdjacentElement(position,section){assert.equal(position,'afterend');sections.push(section);}};
 const document={documentElement:{lang:'ko'},hidden:false,dialog:false,activeElement:null,querySelector(){return this.dialog?{}:null;},createElement(){const label={textContent:''},button={};return{hidden:false,style:{},setAttribute(){},querySelector(selector){return selector==='button'?button:label;},remove(){this.removed=true;},label,button};}};
 const context={api,site:{code:'site'},schedule:'schedule',ready:true};
 const env={module:{exports:{}},document,DemoUI:{},AWSChatContext:()=>context,setInterval(fn){const id=++serial;timers.set(id,fn);return id;},clearInterval(id){timers.delete(id);},addEventListener(name,fn){events.set(name,fn);},removeEventListener(name,fn){if(events.get(name)===fn)events.delete(name);}};
 vm.runInNewContext(fs.readFileSync(require.resolve('../dist/gantt-workflows.js'),'utf8'),env);
 const flow=env.module.exports.create({api,session:{schedule_id:'schedule'},site:{code:'site',role},actor:role});
 return {flow,document,anchor,sections,timers,events,context,tick:()=>[...timers.values()][0]?.(),flush:()=>new Promise(resolve=>setImmediate(resolve))};
}

test('visible workflow notice uses independent case counts and opens the shared queue',async()=>{
 let calls=0;const f=noticeFixture('field',{unplannedWork:async()=>{calls++;return{summary:{total_open:3,awaiting_explanation:2,awaiting_hq:1}};}});
 const dispose=f.flow.mountNotice(f.anchor);await f.flush();const section=f.sections[0];
 assert.equal(calls,1);assert.equal(section.hidden,false);assert.equal(section.style.display,'flex');assert.match(section.label.textContent,/열린 확인 3건 · 현장 설명 필요 2건/);assert.equal(typeof section.button.onclick,'function');
 f.document.hidden=true;await f.tick();assert.equal(calls,1);f.document.hidden=false;f.document.dialog=true;await f.tick();assert.equal(calls,1);f.document.dialog=false;f.document.activeElement={matches:()=>true};await f.tick();assert.equal(calls,1);
 dispose();assert.equal(f.timers.size,0);assert.equal(section.removed,true);
});

test('notice polls do not overlap and stale identity responses remove the old notice',async()=>{
 let resolve,calls=0;const f=noticeFixture('hq',{unplannedWork:()=>{calls++;return new Promise(r=>resolve=r);}});
 f.flow.mountNotice(f.anchor);await f.tick();assert.equal(calls,1);
 f.context.site={code:'other'};resolve({summary:{total_open:7,awaiting_hq:7}});await f.flush();
 assert.equal(f.sections[0].removed,true);assert.equal(f.timers.size,0);assert.equal(f.sections[0].label.textContent,'');
});

test('remount and page exit dispose a single notice poll, while viewers make no request',async()=>{
 const f=noticeFixture('hq',{unplannedWork:async()=>({summary:{total_open:0}})});
 f.flow.mountNotice(f.anchor);await f.flush();assert.equal(f.sections[0].hidden,true);
 f.flow.mountNotice(f.anchor);await f.flush();assert.equal(f.sections[0].removed,true);assert.equal(f.timers.size,1);
 f.events.get('pagehide')();assert.equal(f.sections[1].removed,true);assert.equal(f.timers.size,0);
 let calls=0;const viewer=noticeFixture('viewer',{unplannedWork:async()=>{calls++;}});viewer.flow.mountNotice(viewer.anchor);assert.equal(calls,0);assert.equal(viewer.sections.length,0);
});

test('field home and HQ schedule load mount visible notification entry points',()=>{
 const fs=require('node:fs'),vm=require('node:vm');
 assert.match(fs.readFileSync(require.resolve('../dist/pages/field-api.js'),'utf8'),/liveActions\?\.notice\?\.\(\$\('\.field-title'\)\)/);
 const native=fs.readFileSync(require.resolve('../dist/pages/aws-native.js'),'utf8');
 const binding=native.match(/if\(page==='gantt'\)\{noticeCleanup\?\.\(\);noticeCleanup=actions\?\.notice\?\.\(\$\('\.heading'\)\);\}/)?.[0];
 assert.ok(binding,'Gantt must dispose the prior notice before mounting its next notice');
 const heading={},calls=[],context={page:'gantt',noticeCleanup:()=>calls.push('old disposed'),
  $:selector=>{assert.equal(selector,'.heading');return heading;},
  actions:{notice:anchor=>{assert.equal(anchor,heading);calls.push('mounted');return()=>calls.push('new disposed');}}};
 vm.runInNewContext(binding,context);context.noticeCleanup();
 assert.deepEqual(calls,['old disposed','mounted','new disposed']);
});
