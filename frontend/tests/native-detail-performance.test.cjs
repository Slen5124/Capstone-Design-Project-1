const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.env.ALOHA_NATIVE_TEST_SOURCE||path.join(__dirname,'../src/pages/aws-native.js'),'utf8');
const detailSource=source.slice(source.indexOf('  async function detail('),source.indexOf('  function review('));
const task={id:'task-a',source_task_id:'45',task_name:'Wall inspection',processing_route:'ai',status:'ai_observing',
  planned_start:'2025-02-17',planned_finish:'2025-02-21',observations:[],handoffs:[]};
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no});return {promise,resolve,reject}}
const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve()};
function setup({snapshot=task,scope='week'}={}){
  const calls=[],renders=[],errors=[];
  const api=Object.fromEntries(['taskDetail','history','reportInput','dailyRecords'].map(method=>[method,(...args)=>{
    const pending=deferred();calls.push({method,args,...pending});return pending.promise;
  }]));
  const container={dataset:{},innerHTML:'',setAttribute(){},querySelector:()=>({addEventListener(){}}),querySelectorAll:()=>[]};
  const context={api,all:snapshot?[snapshot]:[],selected:'task-a',scope,material:null,generation:1,detailGeneration:0,detailPollTimer:null,
    site:{code:'brea',role:'viewer'},activeSchedule:'schedule-a',detailWeek:()=>scope==='week'?'2025-02-17':'',
    start:()=> '2025-02-17',finish:()=> '2025-02-23',esc:String,short:String,stamp:String,tag:()=>'',sourceChip:()=>'',
    AWSView:{group:()=>''},tone:()=>'',photoFor:()=>null,timeline:()=>'',requests:[],link:()=>'',analysisView:'analysis',
    images:node=>renders.push(node.innerHTML),visionDailyPanel:()=>'',error:e=>errors.push(e),setTimeout:()=>1,clearTimeout(){}};
  vm.createContext(context);vm.runInContext(detailSource,context);
  const by=(method,index=0)=>calls.filter(c=>c.method===method)[index];
  const finishBase=(actual=task)=>{by('taskDetail').resolve(actual);by('history').resolve({items:[]})};
  return {context,container,calls,renders,errors,by,finishBase,run:compact=>context.detail('task-a',container,compact)};
}

test('cold AI detail starts all four reads before task or history finishes',async()=>{
  const h=setup(),done=h.run();
  assert.deepEqual(h.calls.map(c=>c.method).sort(),['dailyRecords','history','reportInput','taskDetail']);
  assert.deepEqual(JSON.parse(JSON.stringify(h.by('dailyRecords').args)),['brea',{
    schedule_id:'schedule-a',date_from:'2025-02-17',date_to:'2025-02-23',task_id:'task-a',limit:31}]);
  assert.equal(h.container.dataset.loaded,'false');
  h.finishBase();h.by('reportInput').resolve({tasks:[]});h.by('dailyRecords').resolve({items:[]});await done;
  assert.equal(h.container.dataset.loaded,'true');assert.equal(h.renders.length,1);assert.equal(h.errors.length,0);
});

test('compact AI Gantt detail never requests heavy report input or daily detail',async()=>{
  const h=setup(),done=h.run(true);h.finishBase();await done;
  assert.deepEqual(h.calls.map(c=>c.method).sort(),['history','taskDetail']);
  assert.equal(h.container.dataset.loaded,'true');
});

test('a changed authoritative task range is fetched without waiting for the speculative daily request',async()=>{
  const h=setup({scope:'pending'}),done=h.run();
  assert.ok(h.by('dailyRecords'),'snapshot range should start immediately');
  assert.equal(h.by('dailyRecords').args[1].date_to,'2025-02-21');
  h.finishBase({...task,planned_start:'2025-02-18',planned_finish:'2025-02-24'});await flush();
  const corrected=h.by('dailyRecords',1);assert.ok(corrected,'new dates need an authoritative daily read');
  assert.deepEqual(JSON.parse(JSON.stringify(corrected.args[1])),{
    schedule_id:'schedule-a',date_from:'2025-02-18',date_to:'2025-02-24',task_id:'task-a',limit:31});
  assert.equal(h.calls.filter(c=>c.method==='reportInput').length,1,'range correction reuses the original report request');
  h.by('reportInput').resolve({tasks:[]});corrected.resolve({items:[]});await done;
  assert.equal(h.container.dataset.loaded,'true');assert.match(h.container.innerHTML,/2025-02-24/);
  h.by('dailyRecords').reject(Error('discarded old range'));await flush();
});

test('a changed actual route ignores speculative AI material and does not wait for it',async()=>{
  const h=setup(),done=h.run();
  assert.ok(h.by('reportInput'),'AI snapshot should start a speculative read');
  h.finishBase({...task,processing_route:'field'});await done;
  assert.equal(h.container.dataset.loaded,'true');assert.equal(h.context.material,null);
  h.by('reportInput').reject(Error('discarded route'));h.by('dailyRecords').reject(Error('discarded route'));await flush();
});

test('actual AI route still loads material when the snapshot was a field task',async()=>{
  const h=setup({snapshot:{...task,processing_route:'field'}}),done=h.run();
  assert.equal(h.by('reportInput'),undefined);h.finishBase();await flush();
  h.by('reportInput').resolve({tasks:[]});h.by('dailyRecords').resolve({items:[]});await done;
  assert.equal(h.container.dataset.loaded,'true');assert.equal(h.errors.length,0);
});

test('selection changed before base reads settle cannot apply speculative results',async()=>{
  const h=setup(),done=h.run(),skeleton=h.container.innerHTML;
  h.context.selected='task-b';h.finishBase();h.by('reportInput')?.resolve({tasks:[{task_id:'task-a'}]});
  h.by('dailyRecords')?.resolve({items:[]});await done;
  assert.equal(h.context.material,null);assert.equal(h.container.innerHTML,skeleton);assert.equal(h.renders.length,0);
});

test('context generation changed while AI reads are pending cannot cache or render their results',async()=>{
  const h=setup(),done=h.run();h.finishBase();await flush();const skeleton=h.container.innerHTML;
  h.context.generation++;h.by('reportInput').resolve({tasks:[{task_id:'task-a'}]});h.by('dailyRecords').resolve({items:[]});await done;
  assert.equal(h.context.material,null);assert.equal(h.container.innerHTML,skeleton);assert.equal(h.renders.length,0);
});

test('failed speculative AI reads retain the base task detail',async()=>{
  const h=setup(),done=h.run();
  assert.ok(h.by('reportInput'),'AI material request should start before base reads');
  h.by('reportInput').reject(Error('report unavailable'));h.by('dailyRecords').reject(Error('daily unavailable'));
  h.finishBase();await done;
  assert.equal(h.container.dataset.loaded,'true');assert.match(h.container.innerHTML,/Wall inspection/);
  assert.equal(h.context.material,null);assert.equal(h.errors.length,0);
});

for(const page of ['gantt','review'])test(page+' hover and focus preload without changing click or keyboard selection',async()=>{
  const selector=page==='gantt'?'#chart':'#task-list',datasetKey=page==='gantt'?'id':'task';
  const handlerLines=source.split(/\r?\n/).filter(line=>line.includes("$('"+selector+"').querySelectorAll('[data-"+datasetKey+"]').forEach"));
  assert.ok(handlerLines.length,page+' must register its real task handlers');
  const binding=handlerLines.join('\n'),loads=[],details=[];
  const rows=[{id:'task-a'},{id:'task-b'}],buttons=rows.map(row=>({dataset:{[datasetKey]:row.id},classList:{toggle(){}},
    setAttribute(){},click(){this.onclick()}}));
  const list={querySelectorAll:()=>buttons},panel={innerHTML:''};
  const context={scope:'pending',focusCompletedWeek(){},rows,selected:'task-a',analysisView:'timeline',$:s=>s===selector?list:panel,
    preloadTask:async row=>loads.push(row.id),detail:(id,node,compact=false)=>details.push({id,compact}),warmTasks(){},images(){}};
  vm.createContext(context);vm.runInContext(binding,context);details.length=0;
  assert.equal(typeof buttons[1].onpointerenter,'function');assert.equal(typeof buttons[1].onfocus,'function');
  await buttons[1].onpointerenter();await buttons[1].onfocus();
  assert.deepEqual(loads,['task-b','task-b']);assert.equal(context.selected,'task-a');assert.equal(details.length,0);
  buttons[1].click();assert.equal(context.selected,'task-b');assert.equal(details.at(-1).compact,page==='gantt');
  if(page==='gantt'){
    let prevented=false;buttons[0].onkeydown({key:'Enter',preventDefault(){prevented=true}});
    assert.equal(prevented,true);assert.equal(context.selected,'task-a');assert.equal(details.at(-1).compact,true);
  }else assert.equal(context.analysisView,'analysis');
});
