const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function setup(customDocument){
  const calls=[],listeners={};
  const document=customDocument||{querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},hidden:false};
  const window={document,addEventListener:(n,f)=>{listeners[n]=f},AlohaI18n:{locale:()=> 'en'},AlohaPunch:{taskCards:()=>'',countActionable:()=>0}};
  const context={window,globalThis:window,AbortController,URL,URLSearchParams,console,setInterval:()=>1,clearInterval(){}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/punch-integration.js'),'utf8'),context);
  const api={request:(url,opts)=>{let resolve;const promise=new Promise(r=>{resolve=r});calls.push({url,opts,resolve});return promise}};
  return {bridge:window.AlohaPunchIntegration,api,calls,listeners};
}
test('field punches query entire site independently of selected Gantt week; reset aborts old requests',async()=>{
  const {bridge,api,calls}=setup();
  bridge.update({api,site:{code:'las-vegas'},role:'field',ready:true,page:'field',tasks:[]});
  assert.equal(calls[0].url,'/sites/las-vegas/punch-items?mine=true');
  const old=calls[0].opts.signal;
  bridge.update({api,site:{code:'brea'},role:'field',ready:true,page:'field',tasks:[]});
  assert.equal(old.aborted,true);assert.equal(calls[1].url,'/sites/brea/punch-items?mine=true');
  calls[0].resolve({items:[{id:'old-secret'}]});calls[1].resolve({items:[]});await Promise.resolve();await Promise.resolve();
  bridge.reset();assert.equal(calls[1].opts.signal.aborted,true);
});
test('viewer/unready context never queries punch data',()=>{
  const {bridge,api,calls}=setup();
  bridge.update({api,site:{code:'brea'},role:'viewer',ready:true,page:'gantt'});
  bridge.update({api,site:{code:'brea'},role:'hq',ready:false,page:'review'});
  assert.equal(calls.length,0);
});
function reviewDocument(){
 const regions=[],lanes={returned:{children:[]},needs:{children:[]}};
 for(const lane of Object.values(lanes))lane.append=node=>{lane.children=lane.children.filter(child=>child!==node);lane.children.push(node);if(!regions.includes(node))regions.push(node);};
 const document={hidden:false,addEventListener(){},
  querySelector:selector=>{
   if(selector==='[data-filter="review"][aria-pressed="true"]')return {};
   for(const key of Object.keys(lanes))if(selector==='#task-list [data-review-lane="'+key+'"]')return lanes[key];
   const match=selector.match(/^\[data-punch-todos="([^"]+)"\]$/);
   return match?regions.find(node=>node.dataset.punchTodos===match[1])||null:null;
  },
  querySelectorAll:selector=>selector==='[data-punch-todos]'||selector==='[data-punch-bridge]'?[...regions]:[],
  createElement:()=>({dataset:{},querySelectorAll:()=>[],querySelector:()=>({}),remove(){
   for(const lane of Object.values(lanes))lane.children=lane.children.filter(node=>node!==this);
   const index=regions.indexOf(this);if(index>=0)regions.splice(index,1);
  }})};
 return {document,lanes,regions};
}
for(const items of [[],[{id:'p1',status:'correction_required'},{id:'p2',status:'review_pending'}]]){
 test('HQ task review keeps punch cards out of both lanes with '+items.length+' punch items',async()=>{
  const {document,lanes,regions}=reviewDocument(),{bridge,api,calls}=setup(document);
  bridge.update({api,site:{code:'las-vegas'},role:'hq',ready:true,page:'review',tasks:[]});
  if(calls[0]){calls[0].resolve({items});await Promise.resolve();await Promise.resolve();}
  bridge.renderPanels();bridge.renderPanels();
  assert.equal(regions.length,0,'task-review lanes must not receive punch summaries');
  assert.ok(Object.values(lanes).every(lane=>lane.children.length===0));
  assert.equal(calls.length,0,'task review must not poll unrelated punch data');
 });
}
test('review entry clears stale punch regions and stays silent on focus',async()=>{
 const {document,lanes,regions}=reviewDocument();
 for(const lane of Object.values(lanes))lane.append(document.createElement('section'));
 const {bridge,api,calls,listeners}=setup(document);
 bridge.update({api,site:{code:'las-vegas'},role:'hq',ready:true,page:'review'});
 await listeners.focus();bridge.renderPanels();
 assert.equal(regions.length,0);assert.equal(calls.length,0);
});
test('Gantt retains one dedicated punch-list entry button',async()=>{
 const buttons=[],header={querySelector:()=>buttons[0]||null,append:node=>buttons.push(node)};
 const document={hidden:false,addEventListener(){},querySelector:selector=>selector==='.head-actions'?header:null,
  querySelectorAll:()=>[],createElement:()=>({dataset:{}})};
 const {bridge,api,calls}=setup(document);
 bridge.update({api,site:{code:'las-vegas'},role:'hq',ready:true,page:'gantt'});
 calls[0].resolve({items:[]});await Promise.resolve();await Promise.resolve();bridge.renderPanels();
 assert.equal(buttons.length,1);assert.equal(buttons[0].textContent,'Punch list');
 assert.equal(typeof buttons[0].onclick,'function');assert.equal(calls.length,1);
});
test('changing schedules within the same site invalidates the old mounted checklist',()=>{
  const {bridge,api,calls}=setup();
  bridge.update({api,site:{code:'las-vegas'},scheduleId:'v001',role:'hq',ready:true,page:'gantt',tasks:[]});
  const first=calls[0].opts.signal;
  bridge.update({api,site:{code:'las-vegas'},scheduleId:'v002',role:'hq',ready:true,page:'gantt',tasks:[]});
  assert.equal(first.aborted,true);assert.equal(calls.length,2);
});
test('hidden underlying workspaces stop polling while the punch page is open',async()=>{
  for(const [file,name] of [['pages/aws-native.js','refreshOverview'],['pages/aws-native.js','refreshReview'],['pages/field-api.js','refreshNotifications']]){
    const source=fs.readFileSync(path.join(__dirname,'../src',file),'utf8');
    const start=source.indexOf('  async function '+name+'(){'),end=source.indexOf('\n  }',start)+4;
    assert.ok(start>=0&&end>start);
    const body=source.slice(start,end).trim();
    await assert.doesNotReject(()=>vm.runInNewContext('('+body+')()',{window:{AlohaPunchIntegration:{isOpen:()=>true}}}),name+' must return before any hidden-page reads');
  }
});
