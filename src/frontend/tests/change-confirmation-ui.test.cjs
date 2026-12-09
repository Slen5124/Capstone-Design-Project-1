const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const W=require('../dist/gantt-workflows.js'),ProjectAPI=require('../dist/project-api.js');

test('both users see the three independent confirmation and application stages',()=>{
 const html=W.approvalHTML({hq:'ok',field:'pending',application:'pending'});
 assert.match(html,/중앙 OK/);assert.match(html,/현장 대기/);assert.match(html,/반영 대기/);
 assert.match(W.approvalHTML({hq:'ok',field:'ok',application:'applied'}),/반영 완료/);
 assert.match(W.approvalHTML({hq:'ok',field:'changes_requested',application:'pending'}),/현장 보완 요청/);
 assert.match(W.approvalHTML({hq:'legacy',field:'legacy',application:'applied'}),/기존 기록/);
 assert.equal(W.approvalHTML(null),'');
});

function harness(role,actor=role){
 const dialogs=[],calls=[],errors=[];
 const dialog=(title,html)=>{
  const buttons=new Map(),count={textContent:''};
  const rebuild=fragment=>{for(const [,id] of fragment.matchAll(/id="([^"]+)"/g))buttons.set(id,{disabled:false,querySelector:()=>count});};rebuild(html);
  const toolbar={insertAdjacentHTML(position,text){html+=text;rebuild(text);},after(){}};
  const d={title,get html(){return html;},buttons,close(){this.el.isConnected=false;},el:{isConnected:true,
   querySelector(selector){if(selector==='.request-log-toolbar .demo-actions')return toolbar;if(selector.startsWith('#'))return buttons.get(selector.slice(1))||null;return null;},querySelectorAll(){return[];}}};
  dialogs.push(d);return d;
 };
 const api={changeRequests:async()=>({items:[]}),unplannedWork:async()=>{calls.push('unplanned');return{summary:{total_open:0}}},
  ganttRevisionState:async()=>{calls.push('state');return{};},scheduleProposals:async()=>({items:[],recipients:[]}),ganttRevisions:async()=>({items:[]})};
 const env={window:{ALOHA:{esc:String},DemoUI:{dialog},AlohaGanttWorkflows:{...W,create:()=>({revisions(){calls.push('revisions')},queue(){calls.push('queue')}})}},Intl,Map,crypto:{randomUUID:()=> 'test-id'},setTimeout};
 vm.runInNewContext(fs.readFileSync(path.resolve(__dirname,'../dist/aws-actions.js'),'utf8'),env);
 const actions=env.window.AWSActions({api,session:{schedule_id:'schedule'},site:{code:'site',role,name:'Site',timezone:'UTC'},actor,refresh:async()=>{},onError:e=>errors.push(e.message)});
 return {actions,dialogs,calls,errors};
}

test('field change window has document send and extension entry without hidden HQ preflight requests',async()=>{
 const h=harness('field');await h.actions.requestList();
 assert.deepEqual([...h.dialogs[0].buttons.keys()],['gantt-proposals','change-extension']);assert.deepEqual(h.calls,[]);assert.deepEqual(h.errors,[]);
});

test('HQ has three top actions and whole-plan apply is inside revision review',async()=>{
 const h=harness('hq');await h.actions.requestList();
 assert.deepEqual([...h.dialogs[0].buttons.keys()],['change-new','gantt-proposals','unplanned-work']);
 h.dialogs[0].buttons.get('gantt-proposals').onclick();await new Promise(resolve=>setImmediate(resolve));
 assert.ok(h.dialogs[1].buttons.has('whole-gantt'));assert.deepEqual(h.errors,[]);
});

test('mismatched actor/site role cannot expose management or sending actions',async()=>{
 const h=harness('field','hq');await h.actions.requestList();assert.equal(h.dialogs[0].buttons.size,0);assert.deepEqual(h.calls,[]);
});

test('confirmation, explicit apply and amendment use scoped API transports',async()=>{
 const calls=[],api=new ProjectAPI({baseUrl:'https://example.test',token:'test',fetcher:async(url,options)=>{calls.push({url,options});return{ok:true,json:async()=>({})}}});
 await api.confirmGanttRevision('site','schedule','revision',{id:'confirmation'});
 await api.applyChange('site','schedule','request',{id:'apply'});
 await api.reviseChange('site','schedule','request',{id:'revise'});
 assert.match(calls[0].url,/\/gantt-revisions\/revision\/confirmation$/);
 assert.match(calls[1].url,/\/change-requests\/request\/apply$/);
 assert.match(calls[2].url,/\/change-requests\/request\/revisions$/);
 assert.ok(calls.every(c=>c.options.method==='POST'));
});
