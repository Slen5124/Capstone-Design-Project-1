'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=process.env.CANDIDATE||path.resolve(__dirname,'../dist');
const source=fs.readFileSync(path.join(root,'aws-actions.js'),'utf8');
const AWSView=require(path.join(root,'aws-view-model.js'));
const request={id:'request-24',task_id:'task-24',status:'pending',request_type:'extension',task_name:'Rough Ceiling Electrical',proposed_finish:'2025-10-06',reason:'Need more time',can_decide:true};
function harness(options={}){
 const calls=[],dialogs=[],errors=[];
 const anchor={isConnected:true,html:'',buttons:[],set innerHTML(html){this.html=html;this.buttons=[...html.matchAll(/data-request-outcome="(accept|reject)"/g)].map(([,outcome])=>({dataset:{requestOutcome:outcome}}))},get innerHTML(){return this.html},querySelectorAll(){return this.buttons}};
 const context={AWSView,window:{AWSView,ALOHA:{esc:v=>String(v??'').replaceAll('<','&lt;')},DemoUI:{dialog(title,html){const body={value:'',focus(){}},alert={textContent:''},button={disabled:false},form={elements:{body},querySelector:s=>s==='[role=alert]'?alert:button};const d={title,html,form,closed:false,el:{querySelector:()=>form},close(){this.closed=true}};dialogs.push(d);return d}}},crypto:{randomUUID:()=> 'decision-24'},Intl,Map,Error};
 context.window.AlohaI18n={locale:()=>options.english?'en-US':'ko-KR'};
 vm.createContext(context);vm.runInContext(source,context);
 const api={requestDetail:async(...args)=>{calls.push(['detail',...args]);return {...request,...options.response}},decide:async(...args)=>{calls.push(['decide',...args]);if(options.fail)throw Error('Conflict');}};
 const actions=context.window.AWSActions({api,session:{schedule_id:'schedule-lv'},site:{code:'las-vegas',role:options.role||'hq',timezone:'America/Los_Angeles',name:'Las Vegas'},refresh:async()=>calls.push(['refresh']),onError:e=>errors.push(e.message)});
 return{calls,dialogs,errors,anchor,actions,async mount(current=()=>true){await actions.mountRequestReview(anchor,request,{id:'task-24',planned_start:'2025-09-19',planned_finish:'2025-09-30'},[],current)},click(outcome){anchor.buttons.find(b=>b.dataset.requestOutcome===outcome)?.onclick()}};
}
test('pending request exposes separate decisions with current and proposed dates',async()=>{
 const h=harness();await h.mount();assert.deepEqual(h.anchor.buttons.map(b=>b.dataset.requestOutcome).sort(),['accept','reject']);
 assert.match(h.anchor.html,/2025\.09\.30/);assert.match(h.anchor.html,/2025\.10\.06/);
 assert.equal(h.calls.filter(c=>c[0]==='decide').length,0);
});
test('inline acceptance reuses scoped decision API and refreshes without opening request thread',async()=>{
 const h=harness();await h.mount();h.click('accept');const d=h.dialogs[0];d.form.elements.body.value='Approved';
 await d.form.onsubmit({preventDefault(){},submitter:{disabled:false}});
 const call=h.calls.find(c=>c[0]==='decide');assert.deepEqual(call.slice(1,4),['las-vegas','schedule-lv','request-24']);
 assert.equal(call[4].outcome,'accept');assert.equal(call[4].body,'Approved');assert.equal(d.closed,true);assert.equal(h.calls.filter(c=>c[0]==='refresh').length,1);assert.equal(h.calls.filter(c=>c[0]==='detail').length,1);
});
test('inline rejection requires a reason and never reviews the evidence event',async()=>{
 const h=harness();await h.mount();h.click('reject');const d=h.dialogs[0];
 await d.form.onsubmit({preventDefault(){},submitter:{disabled:false}});assert.equal(h.calls.some(c=>c[0]==='decide'),false);assert.match(d.form.querySelector('[role=alert]').textContent,/사유/);
 d.form.elements.body.value='Explain the requested extension';await d.form.onsubmit({preventDefault(){},submitter:{disabled:false}});assert.equal(h.calls.find(c=>c[0]==='decide')[4].outcome,'reject');
});
test('viewer, resolved and unpermitted requests have no inline decision buttons',async()=>{
 for(const options of [{role:'viewer'},{response:{status:'rejected',can_decide:false}},{response:{can_decide:false}}]){const h=harness(options);await h.mount();assert.equal(h.anchor.buttons.length,0)}
});
test('detached or stale task views never receive request controls',async()=>{
 for(const detached of [true,false]){const h=harness();h.anchor.isConnected=!detached;await h.mount(()=>detached);assert.equal(h.anchor.buttons.length,0)}
});
test('mismatched task or request IDs cannot render decision controls',async()=>{
 for(const response of [{task_id:'other-task'},{id:'other-request'}]){const h=harness({response});await h.mount();assert.equal(h.anchor.buttons.length,0);assert.match(h.anchor.html,/확인|일치/)}
});
test('server conflict keeps decision dialog open with an actionable error',async()=>{
 const h=harness({fail:true});await h.mount();h.click('accept');const d=h.dialogs[0];await d.form.onsubmit({preventDefault(){},submitter:{disabled:false}});assert.equal(d.closed,false);assert.equal(d.form.querySelector('[role=alert]').textContent,'Conflict');assert.equal(h.calls.filter(c=>c[0]==='refresh').length,0);
});
test('start-only schedule changes retain their unchanged finish and English controls',async()=>{
 const h=harness({english:true,response:{request_type:'schedule',proposed_start:'2025-09-18',proposed_finish:null}});await h.mount();assert.match(h.anchor.html,/2025\.09\.18 ~ 2025\.09\.30/);assert.match(h.anchor.html,/Reject change request/);assert.match(h.anchor.html,/Accept and apply change/);
});
test('changing context after opening a decision cannot send an old request',async()=>{
 let current=true;const h=harness();await h.mount(()=>current);h.click('accept');current=false;const d=h.dialogs[0];await d.form.onsubmit({preventDefault(){},submitter:{disabled:false}});assert.equal(h.calls.some(c=>c[0]==='decide'),false);assert.match(d.form.querySelector('[role=alert]').textContent,/화면/);
});
test('AI source changes to field evidence only for actionable handoffs or their field proof',()=>{
 const ai={processing_route:'ai',status:'observation_review_pending'};
 assert.equal(AWSView.source(ai),'ai');
 assert.equal(AWSView.source({...ai,status:'rejected',handoffs:[{details:{source:'ai_review_rejection'}}]}),'field');
 assert.equal(AWSView.source({...ai,status:'review_pending',latest_submission:{details:{field_handoff_ids:['handoff-28']}}}),'field');
 assert.equal(AWSView.source({...ai,latest_submission:{details:{progress_percent:35}}}),'ai');
 assert.equal(AWSView.source({...ai,latest_submission:{details:{field_handoff_ids:['old-handoff']}}}),'ai');
 assert.equal(AWSView.source({processing_route:'field'}),'field');
});
test('changing language refreshes current review controls without changing the selection',()=>{
 const native=fs.readFileSync(path.join(root,'pages/aws-native.js'),'utf8');
 const hook=native.split(/\r?\n/).find(line=>line.includes("document.addEventListener('aloha:language-changed'"));
 const calls=[],listeners={},panel={};const context={document:{addEventListener:(name,fn)=>listeners[name]=fn},updateLocalizedSiteNames(){},page:'review',material:null,selected:'task-24',detail:(id,el)=>calls.push([id,el]),$:()=>panel};
 vm.runInNewContext(hook,context);listeners['aloha:language-changed']();assert.deepEqual(calls,[['task-24',panel]]);assert.equal(context.selected,'task-24');
});
