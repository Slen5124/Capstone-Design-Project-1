const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.resolve(__dirname,'../dist'),V=require(path.join(root,'aws-view-model.js'));
const source=fs.readFileSync(path.join(root,'pages/field-api.js'),'utf8'),moduleContext={module:{exports:{}}};
const fieldStart=source.indexOf('const FieldAPI =');
vm.runInNewContext(source.slice(fieldStart,source.indexOf('\n(() => {',fieldStart)),moduleContext);
const F=moduleContext.module.exports;
const task=(previous=100,completed=true)=>({id:'task-1',status:completed?'confirmed':'accepted',processing_route:'field',
 latest_submission:{id:'prior-proof',details:{progress_percent:previous}},
 submission_context:{previous_submission_id:'prior-proof',previous_progress_percent:previous,completion_event_id:completed?'prior-completion':null,
 completed_at:completed?'2025-10-03T18:00:00Z':null,requires_completed_confirmation:completed,is_reopened:false}});

test('confirmed resubmission requests confirmation bound to the previous proof and completion',()=>{
 const t=task(),before=JSON.stringify(t),check=F.submissionCheck(t,100);
 assert.match(check.message,/완료/);assert.equal(check.confirmation.completed_task,true);assert.equal(check.confirmation.progress_decrease,false);
 assert.equal(check.confirmation.previous_submission_id,'prior-proof');assert.equal(check.confirmation.completion_event_id,'prior-completion');
 assert.equal(JSON.stringify(t),before);
});
test('any decrease uses the immediately prior submitted value, including decimal and zero values',()=>{
 for(const [previous,value] of [[80,79.99],[0.01,0],[100,80]]){
  const check=F.submissionCheck(task(previous,false),value,'en');
  assert.match(check.message,new RegExp(previous+'%'));assert.match(check.message,new RegExp(value+'%'));
  assert.equal(check.confirmation.progress_decrease,true);assert.equal(check.confirmation.completed_task,false);
 }
});
test('two warning reasons are combined into one confirmation without suppressing either flag',()=>{
 const check=F.submissionCheck(task(),80,'en');
 assert.match(check.message,/completed/i);assert.match(check.message,/100%/);assert.match(check.message,/80%/);
 assert.equal(check.confirmation.completed_task,true);assert.equal(check.confirmation.progress_decrease,true);
});

test('confirmation follows the actual BCP47 locale returned by the language setting',()=>{
 for(const locale of ['en-US','en-GB'])assert.match(F.submissionCheck(task(),80,locale).message,/previous report of 100%/);
 assert.match(F.submissionCheck(task(),80,'ko-KR').message,/직전 보고 100%/);
});
test('a display-only weekly snapshot never replaces an explicitly absent workflow predecessor',()=>{
 const t=task();t.latest_submission={id:'weekly-snapshot',details:{kind:'weekly_snapshot',progress_percent:100}};
 t.submission_context.previous_submission_id=null;t.submission_context.previous_progress_percent=null;
 const check=F.submissionCheck(t,80);
 assert.equal(check.confirmation.completed_task,true);assert.equal(check.confirmation.progress_decrease,false);
 assert.equal(check.confirmation.previous_submission_id,null);assert.ok(!check.message.includes('100%'));
});
test('equal and higher ordinary submissions need no confirmation and first report has no fabricated predecessor',()=>{
 for(const value of [80,100])assert.equal(F.submissionCheck(task(80,false),value).confirmation,null);
 assert.equal(F.submissionCheck({status:'planned'},0).confirmation,null);
 for(const value of [NaN,Infinity,-1,101])assert.throws(()=>F.submissionCheck(task(),value));
});
test('completed tasks from previous weeks remain available once in the reported tab',()=>{
 const done=task(),home={tasks:[],counts:{}},result=F.fieldWork(home,[done,done]);
 assert.equal(result.tasks.length,1);assert.equal(result.tasks[0].field_carryover,false);assert.equal(F.reported(result.tasks[0]),true);
 assert.equal(result.counts.needs_field_action,0);
});

test('old completed tasks stay in submitted history without inflating this week or its All filter',()=>{
 const done=task(),result=F.fieldWork({tasks:[],counts:{total:0}},[done]);
 assert.equal(result.counts.total,0);assert.equal(result.tasks[0].field_history_only,true);
 const line=source.split(/\r?\n/).find(x=>x.includes('const items = home.tasks.filter'));
 for(const [filter,count] of [['all',0],['submitted',1]]){
  const c={home:result,filter,reportNeeded:new Set(),FieldAPI:F};vm.runInNewContext(line+';globalThis.result=items;',c);assert.equal(c.result.length,count);
 }
});

test('a new reopened round outside the selected week still appears in current work',()=>{
 const reopened=task();reopened.status='review_pending';reopened.submission_context.is_reopened=true;
 const result=F.fieldWork({tasks:[],counts:{}},[reopened]);
 assert.equal(result.counts.total,1);assert.equal(result.tasks[0].field_history_only,false);
});
test('HQ labels a reopened task and AI resubmission as field evidence while keeping its current review state',()=>{
 const t=task();t.status='review_pending';t.processing_route='ai';t.submission_context.is_reopened=true;
 t.latest_submission.details={progress_percent:80,submission_confirmation:{completion_event_id:'prior-completion',previous_progress_percent:100,progress_decrease:true,completed_task:true}};
 assert.equal(V.group(t),'review');assert.ok(V.statusLabels(t).includes('완료 후 재보고'));assert.equal(V.source(t),'field');
 assert.deepEqual(V.resubmission(t),{completed_at:'2025-10-03T18:00:00Z',previous_progress_percent:100,progress_percent:80,progress_decrease:true});
 t.status='confirmed';t.submission_context.is_reopened=false;assert.equal(V.resubmission(t),null);assert.equal(V.source(t),'field');
});

function formHarness({value=80,initial=task(),accept=true,failOnce=false}={}){
 const first=source.indexOf('      form.onsubmit = async e => {'),last=source.indexOf('\n      };',first)+9;
 assert.ok(first>0&&last>first);
 const calls=[],control={disabled:false},alert={textContent:''},form={elements:[control],isConnected:true};let live=true,attempt=0;
 const c={form,alert,active:()=>live,canSubmit:true,photo:{type:'image/jpeg'},submitting:false,committed:false,preparedSubmission:null,
  submissionId:'new-proof',uploadId:'upload-1',uploaded:null,progress:{valueAsNumber:value},periodStart:'2025-09-29',code:'site',scheduleId:'schedule',id:'task-1',handoff:null,
  $:selector=>({value:selector==='#api-captured'?'2025-10-03T12:00':'progress explanation'}),
  api:{invalidate(){calls.push(['invalidate'])},taskDetail:async()=>{calls.push(['fresh']);return initial},upload:async()=>{calls.push(['upload']);return{id:'file-1'}},submit:async(...args)=>{calls.push(['submit',args[3]]);if(failOnce&&attempt++===0)throw Error('network')}},
  FieldAPI:F,window:{AlohaI18n:{locale:()=> 'en'}},confirmSubmission:async check=>{if(check.message)calls.push(['confirm',check]);return !check.message||accept},
  U:{toast(){}},loadHome:async()=>{},send:{disabled:false},Date,crypto:{randomUUID:()=> 'next-proof'}};
 vm.createContext(c);vm.runInContext(source.slice(first,last),c);
 return {c,calls,control,setLive:value=>live=value,send:()=>c.form.onsubmit({preventDefault(){}})};
}
test('canceling the actual submission handler keeps the draft and makes no upload or submission',async()=>{
 const h=formHarness({accept:false});await h.send();
 assert.deepEqual(h.calls.map(x=>x[0]),['invalidate','fresh','confirm']);assert.equal(h.control.disabled,false);assert.equal(h.c.committed,false);assert.ok(h.c.photo);
});
test('confirmed submission checks fresh state before uploading and binds both warnings',async()=>{
 const h=formHarness();await h.send();assert.deepEqual(h.calls.map(x=>x[0]),['invalidate','fresh','confirm','upload','submit']);
 const payload=h.calls.find(x=>x[0]==='submit')[1];assert.equal(payload.confirmation.completed_task,true);assert.equal(payload.confirmation.progress_decrease,true);
 assert.equal(payload.confirmation.previous_submission_id,'prior-proof');assert.equal(payload.progress_percent,80);
});
test('network retry reuses the prepared payload, confirmation and uploaded photo',async()=>{
 const h=formHarness({failOnce:true});await h.send();await h.send();
 assert.equal(h.calls.filter(x=>x[0]==='fresh').length,1);assert.equal(h.calls.filter(x=>x[0]==='confirm').length,1);assert.equal(h.calls.filter(x=>x[0]==='upload').length,1);
 const sent=h.calls.filter(x=>x[0]==='submit');assert.equal(sent.length,2);assert.equal(JSON.stringify(sent[0][1]),JSON.stringify(sent[1][1]));
});
test('leaving the field detail while its fresh state is loading cannot submit to an old task',async()=>{
 const h=formHarness();h.c.api.taskDetail=async()=>{h.setLive(false);return task()};await h.send();assert.equal(h.calls.some(x=>x[0]==='upload'||x[0]==='submit'),false);
});
test('a server409 invalidates the confirmation and the next manual retry checks the latest predecessor',async()=>{
 const h=formHarness();let writes=0;
 h.c.api.submit=async(...args)=>{h.calls.push(['submit',args[3]]);if(writes++===0)throw Object.assign(Error('stale'),{status:409})};
 await h.send();assert.equal(h.c.preparedSubmission,null);
 const current=task(90,false);current.submission_context.previous_submission_id='another-proof';h.c.api.taskDetail=async()=>{h.calls.push(['fresh']);return current};
 await h.send();const sent=h.calls.filter(x=>x[0]==='submit');
 assert.equal(sent[1][1].confirmation.previous_submission_id,'another-proof');assert.notEqual(sent[0][1].id,sent[1][1].id);
 assert.equal(h.calls.filter(x=>x[0]==='confirm').length,2);
});
test('leaving or editing the form during confirmation cannot submit the old payload',async()=>{
 for(const edit of [false,true]){const h=formHarness();h.c.confirmSubmission=async()=>{if(edit)h.c.submissionId='edited-proof';else h.setLive(false);return true};await h.send();assert.equal(h.calls.some(x=>x[0]==='upload'||x[0]==='submit'),false);}
});
test('confirmation dialog reuses existing modal close/cancel semantics and escapes displayed text',async()=>{
 const start=source.indexOf('  function confirmSubmission('),end=source.indexOf('  async function attachments(',start);
 for(const decision of ['cancel','close','confirm']){
  const buttons={};let options,html;
  const c={U:{dialog(title,body,settings){html=body;options=settings;return{el:{querySelector:key=>buttons[key]||=( {})},close(){settings.onClose()}}}},esc:v=>String(v).replaceAll('<','&lt;')};
  vm.createContext(c);vm.runInContext(source.slice(start,end),c);
  const pending=c.confirmSubmission({title:'confirm',message:'<unsafe>100% → 80%',acceptLabel:'submit',cancelLabel:'back'});
  assert.ok(!html.includes('<unsafe>'));
  if(decision==='close')options.onClose();else buttons[decision==='confirm'?'[data-submit-confirm]':'[data-submit-cancel]'].onclick();
  assert.equal(await pending,decision==='confirm');
 }
});
test('an explicit pending link to a closed site opens review instead of forcing completion history',()=>{
 const native=fs.readFileSync(path.join(root,'pages/aws-native.js'),'utf8');
 const line=native.split(/\r?\n/).find(x=>x.includes("if(!['schedule','review','done'].includes(filter))"));
 const c={filter:'all',scope:'pending',site:{lifecycle_status:'closed'}};vm.runInNewContext(line,c);assert.equal(c.filter,'review');
});
test('closed-site navigation exposes its deduplicated pending task count and review destination',()=>{
 const lifecycle=fs.readFileSync(path.join(root,'site-lifecycle.js'),'utf8'),start=lifecycle.indexOf('  function closedList(');
 const element=(tag,text='',className='')=>({tag,textContent:text,className,dataset:{},children:[],setAttribute(){},append(...children){this.children.push(...children)}});
 const c={el:element,window:{}};vm.createContext(c);vm.runInContext(lifecycle.slice(start,lifecycle.indexOf('  function closedMenu(',start)),c);
 const closed={code:'closed-site',name:'closed',pending_actions:{task_count:1,total:2}};
 const list=c.closedList({catalogue:[],link:(page,w,id)=>'/fe/'+page+'?site='+id},[closed]);
 const entry=list.children[0];assert.match(entry.href,/01-hq-review/);assert.match(entry.href,/scope=pending/);
 assert.equal(entry.children.at(-1).textContent,'1');assert.equal(entry.children[0].dataset.siteNameId,'closed-site');
});
test('HQ detail explicitly shows the previous completion and confirmed percentage decrease in both languages',()=>{
 const native=fs.readFileSync(path.join(root,'pages/aws-native.js'),'utf8'),start=native.indexOf('      const resubmissionInfo='),end=native.indexOf('\n      const facts=',start);
 assert.ok(start>0&&end>start);
 const t=task();t.status='review_pending';t.submission_context.is_reopened=true;t.latest_submission.details={progress_percent:80,submission_confirmation:{previous_progress_percent:100,progress_decrease:true}};
 for(const en of [false,true]){
  const c={t,AWSView:V,reportText:(ko,english)=>en?english:ko,stamp:v=>v,esc:v=>String(v).replaceAll('<','&lt;')};
  vm.createContext(c);vm.runInContext(native.slice(start,end)+'\nglobalThis.result=resubmissionNote;',c);
  assert.match(c.result,en?/Resubmitted after completion/:/완료 후 재보고/);assert.match(c.result,/2025-10-03/);assert.match(c.result,/100% → 80%/);
 }
});
test('active AI observations keep their photo gate while a confirmed task permits deliberate field resubmission',()=>{
 const line=source.split(/\r?\n/).find(x=>x.includes('const aiObserving ='));
 for(const [status,kind,expected] of [['ai_observing','ai',true],['confirmed','ai',false],['rejected','field',false]]){
  const c={task:{status},AWSView:{source:()=>kind}};vm.runInNewContext(line+';globalThis.result=aiObserving;',c);assert.equal(c.result,expected);
 }
});
