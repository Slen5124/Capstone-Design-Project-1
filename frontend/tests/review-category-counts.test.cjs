const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/pages/aws-native.js'),'utf8');
const view=require('../src/aws-view-model.js');
const fn=source.slice(source.indexOf('  function renderReview(){'),source.indexOf('  function timeline('));
const weekContext={scope:'all',start:()=> '2025-03-03'};
vm.createContext(weekContext);vm.runInContext(source.match(/^  const detailWeek=.*$/m)[0]+'\nglobalThis.selectedWeek=()=>detailWeek();',weekContext);
assert.equal(weekContext.selectedWeek(),'','global category detail must not be limited to the selected week');
weekContext.scope='week';assert.equal(weekContext.selectedWeek(),'2025-03-03');
function node(){
 let html='',cache={};return {style:{},remove(){},set innerHTML(value){html=value;cache={}},get innerHTML(){return html},
  querySelectorAll(selector){if(cache[selector])return cache[selector];const key=selector.match(/^\[data-([\w-]+)\]$/)?.[1];
   if(!key)return [];
   return cache[selector]=[...html.matchAll(new RegExp('data-'+key+'="([^"]+)"','g'))].map(m=>({dataset:{[key]:m[1]},classList:{toggle(){}},setAttribute(){}}));}};
}
const nodes=new Map(),$=s=>{if(!nodes.has(s))nodes.set(s,node());return nodes.get(s)};
const tasks=[['p1','planned'],['p2','planned'],['r1','review_pending'],['r2','confirmed'],['d1','confirmed'],['d2','accepted']].map(([id,status])=>({id,status,task_name:id,source_task_id:id}));
const requests=[{task_id:'r2',status:'pending',request_type:'extension'}];
const context={history:{replaceState(){}},link:()=>'',focusCompletedWeek(){},completedWeek:()=>9,completedGroups:(rows,card)=>rows.map(card).join(""),$: $,siteTitle:()=> 'Brea',site:{role:'hq'},all:tasks,tasks:tasks.slice(0,3),requests,scope:'pending',filter:'all',week:9,selected:null,AWSView:view,
 pending:t=>['review_pending','completion_requested','observation_review_pending'].includes(t.status)||requests.some(r=>r.task_id===t.id&&r.status==='pending'),
 actions:{requestList(){}},bindReviewQueueToggle(){},esc:x=>String(x??''),short:x=>x,photoFor:()=>null,sourceChip:()=>'',tag:t=>t.status,images(){},warmTasks(){},preloadTask:async()=>{},detail(){}};
vm.createContext(context);vm.runInContext(fn,context);
const counts=()=>Object.fromEntries([...$('.review-routes').innerHTML.matchAll(/data-filter="(schedule|review|done)"[\s\S]*?<b>(\d+)건<\/b>/g)].map(m=>[m[1],Number(m[2])]));
const topClick=key=>$('.review-routes').querySelectorAll('[data-filter]').find(b=>b.dataset.filter===key).onclick();
const scopeClick=key=>$('.queue').querySelectorAll('[data-scope]').find(b=>b.dataset.scope===key).onclick();
const shown=()=>$('.queue').querySelectorAll('[data-task]').map(x=>x.dataset.task);
context.renderReview();assert.deepEqual(counts(),{schedule:2,review:2,done:2},'header counts must describe all tasks while the pending list is selected');
assert.deepEqual(shown(),['r1','r2']);assert.match($('.review-routes').innerHTML,/전체 작업 6건/);
topClick('done');assert.deepEqual(shown(),['d1','d2'],'done includes accepted outcomes and excludes completed tasks with pending changes');
topClick('schedule');assert.deepEqual(shown(),['p1','p2']);
topClick('review');assert.deepEqual(shown(),['r1','r2']);
topClick('all');assert.equal(shown().length,6);
scopeClick('week');assert.equal(shown().length,3);assert.deepEqual(counts(),{schedule:2,review:2,done:2});
scopeClick('completed');assert.deepEqual(shown(),['d1','d2']);assert.deepEqual(counts(),{schedule:2,review:2,done:2});
context.tasks=[];scopeClick('week');assert.deepEqual(shown(),[]);assert.deepEqual(counts(),{schedule:2,review:2,done:2},'empty week does not erase other categories');
console.log('PASS: all-site category counts remain consistent across list scopes; every category opens its complete matching list');
