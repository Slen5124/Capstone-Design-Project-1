const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict'),{test}=require('node:test');
const source=fs.readFileSync(process.env.ALOHA_NATIVE_TEST_SOURCE||path.join(__dirname,'../dist/pages/aws-native.js'),'utf8');
const first=source.indexOf('  function ganttProgress()');
assert(first>=0,'Gantt entry must share the current-progress calculation with its orange marker');
const helpers=source.slice(first,source.indexOf('  function weekOptions()',first));
const initialAt=source.indexOf('  let requestedSite=');
const initial=source.slice(initialAt,source.indexOf('  let selected=',initialAt));
const change=source.slice(source.indexOf('  function changeWeek('),source.indexOf('  function addStore('));
function setup({linkedWeek=null,code='brea',current=9,lifecycle='active',stage='active',saved=new Map()}={}){
 const url=new URL('https://example.test/fe/00-site-overview.html?site='+code);
 if(linkedWeek!==null)url.searchParams.set('week',linkedWeek);
 const record={code,timezone:'America/Los_Angeles',lifecycle_status:lifecycle,
  progress_summary:{current_week:current,stage,origin:'2025-01-06',finish:'2025-04-20'}};
 const events=[],context={Intl,Date,URL,Number,String,Event,day:86400000,record,params:url.searchParams,
  mountedURL:url.href,activeSchedule:'schedule-1',activeOrigin:'2025-01-06',
  page:'gantt',chosenSite:code,scope:'week',selected:'task',full:true,filter:'all',location:{href:url.href},
  history:{replaceState(a,b,value){context.lastURL=new URL(String(value),url)}},document:{dispatchEvent(event){events.push(event.type)}},
  AWSConnection:{week:()=>6},weekCount:()=>15,load:()=>{},syncReviewURL(){},
  AlohaTaskSummary:{currentProgress:()=>({week:current,date:'2025-03-03'})},
  localStorage:{getItem(key){context.storageReads=(context.storageReads||0)+1;return saved.get(key)??null},setItem(key,value){saved.set(key,value)}}};
 vm.createContext(context);vm.runInContext(initial+'\nsite=record;\n'+helpers+'\n'+change,context);
 return {context,events,week:()=>vm.runInContext('week',context)};
}

for(const lifecycle of ['active','closed'])test('explicit Brea W6 survives '+lifecycle+' schedule baseline',()=>{
 const h=setup({linkedWeek:'6',lifecycle});h.context.restoreGanttWeek();
 assert.equal(h.week(),6);assert.equal(h.context.lastURL.searchParams.get('week'),'6');
 assert.equal(h.context.lastURL.searchParams.get('site'),'brea');assert.deepEqual(h.events,['aloha:route-state']);
});

test('unlinked active schedule opens its current progress week',()=>{
 const h=setup({current:9});h.context.restoreGanttWeek();assert.equal(h.week(),9);
 assert.equal(h.context.lastURL.searchParams.get('week'),'9');
});

test('unlinked closed schedule opens its last planned week',()=>{
 const h=setup({lifecycle:'closed'});h.context.restoreGanttWeek();assert.equal(h.week(),15);
});

test('unlinked upcoming schedule opens week one',()=>{
 const h=setup({current:null,stage:'upcoming'});h.context.restoreGanttWeek();assert.equal(h.week(),1);
});

test('invalid linked weeks use the current baseline',()=>{
 for(const linkedWeek of ['0','-1','53','999','NaN','oops','7.5','']){
  const h=setup({linkedWeek});h.context.restoreGanttWeek();assert.equal(h.week(),9,linkedWeek);
 }
});

test('stale remembered week cannot replace an explicit site and week link',()=>{
 const saved=new Map([['aloha-gantt-week-v1:las-vegas:schedule-1','12']]);
 const h=setup({linkedWeek:'6',code:'las-vegas',current:4,saved});h.context.restoreGanttWeek();
 assert.equal(h.week(),6);assert.equal(h.context.lastURL.searchParams.get('site'),'las-vegas');
 assert.equal(h.context.storageReads||0,0);assert.equal(saved.values().next().value,'12');
});

test('manual week selection updates the scoped link and resets detail view',()=>{
 const h=setup({linkedWeek:'6'});h.context.restoreGanttWeek();h.context.changeWeek('7');
 assert.equal(h.week(),7);assert.equal(h.context.selected,null);assert.equal(h.context.full,false);
 assert.equal(h.context.lastURL.searchParams.get('week'),'7');assert.equal(h.context.lastURL.searchParams.get('site'),'brea');
});

test('Gantt restores the week after reading all schedule tasks',()=>{
 assert.match(source,/all=\(await api\.tasks\(site\.code,activeSchedule\)\)\.items;restoreGanttWeek\(\)/);
});
