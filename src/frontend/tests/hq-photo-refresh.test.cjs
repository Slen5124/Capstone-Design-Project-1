const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');const {test}=require('node:test');
const source=fs.readFileSync(process.env.ALOHA_NATIVE_TEST_SOURCE||path.join(__dirname,'../dist/pages/aws-native.js'),'utf8');
const at=source.indexOf('  async function refreshReview(){');
function harness(){
 assert.ok(at>=0,'HQ review must refresh while the document remains open');const fn=source.slice(at,source.indexOf('  function changeWeek(',at));
 const old={id:'a',status:'planned'},fresh={id:'a',status:'review_pending',latest_submission:{id:'new',body:'한글 입력',files:[{id:'photo'}]}};
 const calls=[],renders=[];let resolve,reject,modal=false,editing=false,fetching=false;
 const detail={scrollTop:111,dataset:{loaded:'true'}},list={scrollTop:222};
 const c={page:'review',reviewRefreshing:false,reviewRefreshStopped:false,chatReady:true,generation:1,week:16,scope:'week',reviewRange:'custom',selected:'a',filter:'schedule',all:[old],tasks:[old],requests:[],dailyItems:[],dailyError:'',material:null,sites:[],loadedWeek:16,activeSchedule:'schedule',site:{code:'las-vegas',role:'hq'},
 api:{invalidate(){calls.push('invalidate')},tasks(code,schedule,week){if(week)return Promise.resolve({items:[fresh]});calls.push('tasks');return new Promise((a,b)=>{resolve=a;reject=b})},changeRequests:async()=>({items:[]}),dailyRecords:async()=>({items:[]}),sites:async()=>[{code:'las-vegas'}]},
 start:()=> '2025-11-24',finish:()=> '2025-11-30',preload:{cancel(){}},AWSView:{group:t=>t.status==='planned'?'schedule':'review'},syncReviewURL(){calls.push('url');c.scope=c.filter==='review'?'pending':'week'},navigation(){calls.push('navigation')},chatChanged(){},state(){},error(){throw Error('Background polling must not show repeated error toasts')},
 renderReview:async keep=>renders.push({keep,selected:c.selected,filter:c.filter}),detail:async()=>{calls.push('detail-retry');detail.dataset.loaded='true'},
 $:s=>s==='#task-list'?list:detail,window:{scrollX:3,scrollY:42,scrollTo(){calls.push('scroll')}},document:{hidden:false,body:{hasAttribute:()=>fetching},activeElement:{matches:()=>editing},querySelector:()=>modal?{}:null},location:{href:'/current'}};
 vm.createContext(c);vm.runInContext(fn,c);return {c,old,fresh,calls,renders,detail,resolve:x=>resolve({items:x}),reject:e=>reject(e),modal:x=>modal=x,editing:x=>editing=x,fetching:x=>fetching=x};
}
test('updates new field photo/text and keeps selected task with its new status group',async()=>{const h=harness(),p=h.c.refreshReview();h.resolve([h.fresh]);await p;assert.equal(h.c.all[0].latest_submission.body,'한글 입력');assert.equal(h.c.selected,'a');assert.equal(h.c.filter,'review');assert.equal(h.renders.length,1);assert.equal(h.renders[0].keep,true);assert.equal(h.c.reviewRefreshing,false)});
test('unchanged task snapshot does not repaint or start related reads',async()=>{const h=harness(),p=h.c.refreshReview();h.resolve([h.old]);await p;assert.equal(h.renders.length,0);assert.deepEqual(h.calls,['invalidate','tasks'])});
test('hidden tabs, open review dialog, active input, loading, and disposed pages make no request',async()=>{for(const kind of ['hidden','modal','editing','fetching','stopped']){const h=harness();if(kind==='hidden')h.c.document.hidden=true;if(kind==='modal')h.modal(true);if(kind==='editing')h.editing(true);if(kind==='fetching')h.fetching(true);if(kind==='stopped')h.c.reviewRefreshStopped=true;await h.c.refreshReview();assert.equal(h.calls.length,0,kind)}});
test('overlapping timer and focus cannot double the request',async()=>{const h=harness(),p=h.c.refreshReview();await h.c.refreshReview();assert.equal(h.calls.filter(x=>x==='tasks').length,1);h.resolve([h.fresh]);await p});
test('old generation/site/schedule/week/scope response cannot replace current state',async()=>{for(const kind of ['generation','site','activeSchedule','week','scope','reviewRange']){const h=harness(),p=h.c.refreshReview();if(kind==='site')h.c.site={code:'brea'};else h.c[kind]=kind==='week'?8:kind==='generation'?2:'changed';h.resolve([h.fresh]);await p;assert.equal(h.renders.length,0,kind);assert.equal(h.c.all[0].status,'planned',kind)}});
test('a dialog opened while the request was pending keeps its text and defers repaint',async()=>{const h=harness(),p=h.c.refreshReview();h.modal(true);h.resolve([h.fresh]);await p;assert.equal(h.renders.length,0);assert.equal(h.c.all[0].status,'planned')});
test('failed read preserves current data and permits next poll',async()=>{const h=harness(),p=h.c.refreshReview();h.reject(Error('temporary network failure'));await p;assert.equal(h.renders.length,0);assert.equal(h.c.reviewRefreshing,false);const retry=h.c.refreshReview();h.resolve([h.fresh]);await retry;assert.equal(h.renders.length,1)});
test('task switches during read retain the user current selection',async()=>{const h=harness();h.c.all.push({id:'b',status:'planned'});const p=h.c.refreshReview();h.c.selected='b';h.resolve([h.fresh,{id:'b',status:'planned'}]);await p;assert.equal(h.c.selected,'b');assert.equal(h.c.filter,'schedule')});
test('focus and visibility resume both scoped refreshers while page exit stops review polling',()=>{
 assert.ok(source.includes('setInterval(refreshReview,10000)'));assert.ok(source.includes('clearInterval(reviewRefreshTimer)'));
 const start=source.indexOf("  for(const event of ['focus','visibilitychange']){");assert.ok(start>=0);
 const binding=source.slice(start,source.indexOf('\n  }',start)+4),listeners=new Map(),calls=[];
 vm.runInNewContext(binding,{window:{addEventListener:(event,callback)=>listeners.set('window:'+event,callback)},
  document:{addEventListener:(event,callback)=>listeners.set('document:'+event,callback)},
  refreshOverview:()=>calls.push('overview'),refreshReview:()=>calls.push('review')});
 assert.equal(listeners.size,2);listeners.get('window:focus')();listeners.get('document:visibilitychange')();
 assert.deepEqual(calls,['overview','review','overview','review']);
});
test('own URL scope transition still restores scroll',async()=>{const h=harness(),p=h.c.refreshReview();h.resolve([h.fresh]);await p;assert.equal(h.c.scope,'pending');assert.ok(h.calls.includes('scroll'))});
test('unchanged data retries previously failed task detail',async()=>{const h=harness();h.detail.dataset.loaded='error';const p=h.c.refreshReview();h.resolve([h.old]);await p;assert.ok(h.calls.includes('detail-retry'));assert.equal(h.detail.dataset.loaded,'true')});
test('week selector focus does not suspend photo refresh after choosing a week',async()=>{const h=harness();h.c.document.activeElement.matches=selector=>selector.split(',').includes('select');const p=h.c.refreshReview();assert.equal(h.calls.filter(x=>x==='tasks').length,1);h.resolve([h.old]);await p});
