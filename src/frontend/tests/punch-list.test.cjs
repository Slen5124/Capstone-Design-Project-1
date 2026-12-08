const {test}=require('node:test');
const assert=require('node:assert/strict');
const {PunchState,mount,taskCards,countActionable,validateDraft,checklistRows,inspectionDraft}=require('../src/punch-list.js');
const row={id:'p1',number:1,title:'Ceiling panel',location_text:'Fitting room',status:'correction_required',version:2,round:1,can_submit:true};
const response={items:[row],counts:{total:1},role:'field',user_id:'field1'};
const fixture=()=>({request:async()=>response,upload:async(code,file,{id})=>({id})});
const canonicalTasks=n=>Array.from({length:n},(_,i)=>({id:'task-'+i,task_name:'Canonical task '+i,source_task_id:String(i+1),status:i%2?'planned':'confirmed',processing_route:i%3?'ai':'field',start:'2025-01-06',finish:'2025-01-10'}));

test('default checklist projects all 51 tasks as not inspected without writing fake punch records',()=>{
 const tasks=canonicalTasks(51),before=JSON.stringify(tasks),rows=checklistRows(tasks,[],{scheduleId:'schedule'});
 assert.equal(rows.length,51);assert.ok(rows.every(row=>row.kind==='task'&&row.status==='uninspected'&&row.items.length===0));
 assert.equal(rows[0].task.status,'confirmed');assert.equal(rows[1].task.processing_route,'ai');assert.equal(JSON.stringify(tasks),before);
});
test('initial O/X draft references its original task, while O needs no correction reason or deadline',()=>{
 const task={...canonicalTasks(1)[0],surface_type:'ceiling'};
 const pass=inspectionDraft(task,{scheduleId:'s1',outcome:'pass'}),fail=inspectionDraft(task,{scheduleId:'s1',outcome:'fail'});
 assert.equal(pass.task_id,task.id);assert.equal(pass.schedule_id,'s1');assert.equal(pass.title,task.task_name);assert.equal(pass.element,'ceiling');assert.equal(pass.outcome,'pass');
 assert.equal(pass.location_text,'');assert.equal(pass.assignee_id,'');assert.deepEqual(pass.files,[]);
 assert.doesNotThrow(()=>validateDraft({...pass,location_text:'Actual room',assignee_id:'field',files:[{}]},'en'));
 assert.throws(()=>validateDraft({...fail,location_text:'Actual room',assignee_id:'field',files:[{}]},'en'),/reason/i);
});
test('task groups retain multiple findings and standalone or other-schedule findings without key collisions',()=>{
 const tasks=canonicalTasks(2),items=[{...row,id:'one',task_id:'task-0',schedule_id:'s1'},{...row,id:'two',task_id:'task-0',schedule_id:'s1',status:'closed'},{...row,id:'unlinked'},{...row,id:'orphan',task_id:'missing',schedule_id:'s1'},{...row,id:'archive',task_id:'task-1',schedule_id:'s2'}];
 const rows=checklistRows(tasks,items,{scheduleId:'s1'});
 assert.equal(rows.length,5);assert.equal(rows[0].items.length,2);assert.equal(rows[0].status,'correction_required');assert.equal(rows[1].status,'uninspected');
 assert.equal(new Set(rows.map(row=>row.key)).size,rows.length);assert.deepEqual(rows.filter(row=>row.kind==='standalone').map(row=>row.items[0].id),['unlinked','orphan','archive']);
});
test('authoritative task scan fetches all pages independent of the supplied weekly context',async()=>{
 for(const n of [500,501]){
  const tasks=canonicalTasks(n),calls=[],api={request:async path=>{calls.push(path);if(path.includes('/tasks?')){const offset=Number(new URL('https://local'+path).searchParams.get('offset'));return {items:tasks.slice(offset,offset+500)};}return {...response,items:[]};}};
  const s=new PunchState({api,siteCode:'las-vegas',scheduleId:'s1',tasks:[tasks[0]]});await s.refresh();
  assert.equal(s.tasks.length,n);assert.equal(calls.filter(path=>path.includes('/tasks?')).length,2);assert.ok(calls.every(path=>!path.includes('week_start')));
 }
});
test('complete parent task snapshot is reused without task requests, including repeated status polls',async()=>{
 const calls=[],tasks=canonicalTasks(51),api={request:async path=>{calls.push(path);return {...response,items:[]};}};
 const s=new PunchState({api,siteCode:'las-vegas',scheduleId:'s1',tasks,tasksComplete:true});await s.refresh();await s.refresh();
 assert.equal(s.tasks.length,51);assert.equal(calls.filter(path=>path.includes('/tasks?')).length,0);assert.notEqual(s.tasks,tasks);
});
test('incomplete snapshot performs one full scan, polling reuses it, and manual refresh rechecks tasks',async()=>{
 const calls=[],api={request:async path=>{calls.push(path);return path.includes('/tasks?')?{items:canonicalTasks(51)}:{...response,items:[]};}};
 const s=new PunchState({api,siteCode:'brea',scheduleId:'s1',tasks:canonicalTasks(1),tasksComplete:false});
 await s.refresh();await s.refresh();assert.equal(calls.filter(path=>path.includes('/tasks?')).length,1);
 await s.refresh({forceTasks:true});assert.equal(calls.filter(path=>path.includes('/tasks?')).length,2);assert.equal(s.tasks.length,51);
});
test('a late canonical task response after site teardown never becomes visible',async()=>{
 let finish;const api={request:async path=>path.includes('/tasks?')?new Promise(resolve=>finish=resolve):response};
 const s=new PunchState({api,siteCode:'brea',scheduleId:'s1'}),pending=s.refresh();
 for(let i=0;i<10&&!finish;i++)await new Promise(resolve=>setImmediate(resolve));assert.ok(finish,'authoritative task fetch must begin');s.destroy();finish({items:canonicalTasks(51)});assert.equal(await pending,false);assert.deepEqual(s.tasks,[]);
});
test('task scan rejects duplicates and rechecks account identity before publishing task names',async()=>{
 const tasks=canonicalTasks(500);let punches=0;
 const duplicate=new PunchState({siteCode:'brea',scheduleId:'s1',api:{request:async path=>path.includes('/tasks?')?{items:tasks}:response}});
 await assert.rejects(()=>duplicate.refresh(),/changed|변경/);assert.deepEqual(duplicate.tasks,[]);
 const switched=new PunchState({siteCode:'brea',scheduleId:'s1',api:{request:async path=>path.includes('/tasks?')?{items:canonicalTasks(2)}:{...response,user_id:++punches>1?'another':'field1'}}});
 await assert.rejects(()=>switched.refresh(),/account|계정/);assert.deepEqual(switched.tasks,[]);
});
test('mounted default renders all 51 tasks and HQ initial O prefills a real create dialog without API writes',async()=>{
 class Element{
  constructor(doc){this.ownerDocument=doc;this.dataset={};this.children=new Map();this.listeners={};this.classList={add(){},remove(){}};}
  querySelector(key){if(!this.children.has(key))this.children.set(key,new Element(this.ownerDocument));return this.children.get(key);}
  querySelectorAll(){return [];}
  addEventListener(key,fn){this.listeners[key]=fn;}
  removeEventListener(key){delete this.listeners[key];}
  append(child){this.ownerDocument.lastDialog=child;}
  replaceChildren(){this.innerHTML='';}
  showModal(){this.open=true;}
  close(){this.open=false;this.listeners.close?.();}
  remove(){this.removed=true;}
  focus(){}
 }
 const document={createElement(){return new Element(document)},addEventListener(){},removeEventListener(){},hidden:false},container=new Element(document),calls=[];
 const api={request:async(path,options={})=>{calls.push({path,options});if(path.includes('/tasks?'))return {items:canonicalTasks(51)};if(path.endsWith('/members'))return {items:[{id:'field1',display_name:'Field owner'}]};return {...response,role:'hq',items:[]};}};
 const controller=mount({container,api,siteCode:'brea',scheduleId:'s1',tasks:[canonicalTasks(1)[0]],language:'en'});await controller.ready;
 assert.equal((container.querySelector('[data-punch-list]').innerHTML.match(/data-punch-task=/g)||[]).length,51);
 assert.match(container.innerHTML,/<option value="all" selected>All<\/option>/);assert.match(container.querySelector('[data-punch-counts]').innerHTML,/All tasks <strong>51/);
 await container.listeners.click({target:{closest:selector=>selector==='[data-punch-task]'?{dataset:{punchTask:'task-0'}}:null}});
 assert.match(container.querySelector('[data-punch-detail]').innerHTML,/O · Record passed inspection/);
 await container.listeners.click({target:{closest:selector=>selector==='[data-punch-action]'?{dataset:{punchAction:'inspect-pass'}}:null}});
 assert.equal(controller.state.draft.task_id,'task-0');assert.equal(controller.state.draft.schedule_id,'s1');assert.equal(controller.state.draft.outcome,'pass');
 assert.match(document.lastDialog.innerHTML,/<textarea name="body" maxlength="4000">/);assert.match(document.lastDialog.innerHTML,/<option value="pass" selected>/);
 assert.equal(calls.filter(call=>call.options.method&&call.options.method!=='GET').length,0);controller.destroy();
});
test('punch to-dos ignore task week and keep a red distinct tag, safely escaping descriptions',()=>{
 const html=taskCards([{...row,title:'<img onerror=bad>',body:'Panel gap needs repair',task_name:'Week 2 task',original_week:2}],{language:'en'});
 assert.match(html,/Punch list rework/);assert.match(html,/punch-tag--rework/);assert.match(html,/Correction required/);
 assert.match(html,/&lt;img onerror=bad&gt;/);assert.doesNotMatch(html,/<img onerror/);
 assert.equal(countActionable([row,{...row,status:'closed'}]),1);
 assert.match(html,/Panel gap needs repair/);
});
test('list refresh includes later pages and refuses mixed accounts between pages',async()=>{
 let mixed=false;const paths=[];
 const api={request:async path=>{paths.push(path);return path.includes('offset=1')?{...response,items:[{...row,id:'p2'}],user_id:mixed?'another':'field1'}:{...response,has_more:true}}};
 const s=new PunchState({api,siteCode:'brea'});await s.refresh();assert.equal(s.items.length,2);assert.match(paths[1],/offset=1/);
 mixed=true;await assert.rejects(()=>s.refresh(),/account|계정/i);assert.deepEqual(s.items,[]);
});
test('failed post retry reuses request id and uploaded photos while retaining draft',async()=>{
 let posts=[],uploads=0,fail=true;
 const api={...fixture(),upload:async(c,f,{id})=>{uploads++;return {id}},request:async(p,o={})=>{if(o.method){posts.push(o.body);if(fail){fail=false;throw Error('offline')}return {...row,status:'review_pending'};}return response}};
 let n=0;const s=new PunchState({api,siteCode:'las-vegas',uuid:()=>String(++n)});await s.refresh();
 s.draft={kind:'submit',item:row,body:'Fixed panels',files:[{file:{name:'photo.jpg',size:50,type:'image/jpeg'},id:'photo1'}]};
 await assert.rejects(()=>s.save(),/offline/);assert.equal(s.draft.body,'Fixed panels');
 await s.save();assert.equal(posts[0].id,posts[1].id);assert.equal(uploads,1);assert.equal(s.draft,null);
});
test('a late response after destroy cannot repopulate the old site',async()=>{
 let finish;const api={request:()=>new Promise(r=>finish=r)};
 const s=new PunchState({api,siteCode:'brea'});const pending=s.refresh();s.destroy();finish(response);
 assert.equal(await pending,false);assert.deepEqual(s.items,[]);
});
test('account changes clear old rows and draft before accepting a refresh',async()=>{
 let current=response;const s=new PunchState({api:{request:async()=>current},siteCode:'brea'});await s.refresh();
 s.draft={body:'private draft'};current={...response,user_id:'another'};
 await assert.rejects(()=>s.refresh(),/account|계정/i);assert.deepEqual(s.items,[]);assert.equal(s.draft,null);
});
test('X needs a reason, submission needs photos, create needs a real assignee',()=>{
 assert.throws(()=>validateDraft({kind:'fail',body:'  '}),/reason|사유/i);
 assert.throws(()=>validateDraft({kind:'submit',body:'Done',files:[]}),/photo|사진/i);
 assert.throws(()=>validateDraft({kind:'create',title:'Defect',location_text:'Entry',body:'Gap',files:[{}]}),/assignee|담당/i);
});
test('current version and submission ID are sent when HQ accepts a remediation',async()=>{
 let posted;const api={request:async(p,o={})=>{if(o.method){posted=o.body;return {...row,status:'closed'}}return {...response,role:'hq'}}};
 const s=new PunchState({api,siteCode:'brea',uuid:()=> 'request1'});await s.refresh();
 s.draft={kind:'pass',item:{...row,status:'review_pending',latest_submission_id:'s1'},body:'Confirmed'};
 await s.save();assert.equal(posted.expected_version,2);assert.equal(posted.target_submission_id,'s1');assert.equal(posted.outcome,'pass');
});
test('create accepts an empty element and sends the linked schedule without touching task state',async()=>{
 let posted,path;const api={...fixture(),request:async(p,o={})=>{if(o.method){posted=o.body;path=p;return row;}return {...response,role:'hq'}}};
 const s=new PunchState({api,siteCode:'brea',uuid:()=> 'id1'});await s.refresh();
 s.draft={kind:'create',title:'Panel',location_text:'Room',assignee_id:'u1',due_date:'2026-12-14',body:'Gap',element:'',schedule_id:'schedule',task_id:'task',files:[{id:'file',uploaded:true}]};
 await s.save();assert.equal(posted.element,'');assert.equal(posted.schedule_id,'schedule');assert.match(path,/punch-items$/);
});
test('HQ can change an assignee and due date without restarting task progress',async()=>{
 let posted,method;const api={request:async(p,o={})=>{if(o.method){posted=o.body;method=o.method;return row;}return {...response,role:'hq'}}};
 const s=new PunchState({api,siteCode:'brea',uuid:()=> 'id1'});await s.refresh();s.draft={kind:'edit',item:row,assignee_id:'new-field',due_date:'2026-12-10'};
 await s.save();assert.equal(method,'PATCH');assert.equal(posted.assignee_id,'new-field');assert.equal(posted.due_date,'2026-12-10');assert.equal(posted.expected_version,2);
});
test('X sends the owner and deadline atomically with the correction reason',async()=>{
 let posted;const api={request:async(p,o={})=>{if(o.method){posted=o.body;return row;}return {...response,role:'hq'}}};
 const s=new PunchState({api,siteCode:'brea',uuid:()=> 'id2'});await s.refresh();
 s.draft={kind:'fail',item:{...row,status:'closed'},body:'Gap remains',assignee_id:'new-field',due_date:'2026-12-12'};
 await s.save();assert.equal(posted.assignee_id,'new-field');assert.equal(posted.due_date,'2026-12-12');assert.equal(posted.outcome,'fail');
});
test('new X requires a deadline; initial O may have none, with localized errors',()=>{
 const d={kind:'create',title:'Panel',location_text:'Room',assignee_id:'u1',body:'Gap',files:[{}]};
 assert.throws(()=>validateDraft(d,'en'),/deadline/i);
 assert.doesNotThrow(()=>validateDraft({...d,outcome:'pass'},'en'));
 assert.doesNotThrow(()=>validateDraft({...d,due_date:'2026-12-14'},'en'));
});
test('clicking a history photo opens an authenticated full-size image and destroy closes it',async()=>{
 class Element{
  constructor(doc){this.ownerDocument=doc;this.dataset={};this.children=new Map();this.listeners={};this.classList={add(){},remove(){}};}
  querySelector(key){if(!this.children.has(key))this.children.set(key,new Element(this.ownerDocument));return this.children.get(key);}
  querySelectorAll(){return [];}
  addEventListener(key,fn){this.listeners[key]=fn;}
  removeEventListener(key){delete this.listeners[key];}
  append(child){this.ownerDocument.lastDialog=child;}
  replaceChildren(){this.innerHTML='';}
  showModal(){this.open=true;}
  close(){this.open=false;this.listeners.close?.();}
  remove(){this.removed=true;}
 }
 const document={createElement(){return new Element(document)},addEventListener(){},removeEventListener(){},hidden:false};
 const container=new Element(document),calls=[];
 const api={...fixture(),file:async(code,id,opts)=>{calls.push({code,id,opts});return new Blob(['photo'],{type:'image/jpeg'});}};
 const controller=mount({container,api,siteCode:'brea'});await controller.ready;
 await container.listeners.click({target:{closest:selector=>selector==='[data-punch-photo]'?{dataset:{punchPhoto:'file1'}}:null}});
 assert.equal(calls[0].code,'brea');assert.equal(calls[0].id,'file1');assert.equal(calls[0].opts.preview,false);
 assert.equal(document.lastDialog.open,true);assert.match(document.lastDialog.querySelector('img').src,/^blob:/);
 controller.destroy();assert.equal(document.lastDialog.open,false);assert.equal(document.lastDialog.removed,true);
});
