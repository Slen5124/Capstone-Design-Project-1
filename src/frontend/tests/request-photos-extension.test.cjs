const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const file='33333333-3333-4333-8333-333333333333',task='22222222-2222-4222-8222-222222222222',request='11111111-1111-4111-8111-111111111111';
function harness(role='field',actor=role){
 const calls=[],dialogs=[],errors=[];let closes=0;
 const current={id:task,task_name:'Ceiling Electrical',source_task_id:'24',planned_start:'2025-09-19',planned_finish:'2025-09-30'};
 const record={id:request,task_id:task,task_name:current.task_name,source_task_id:'24',request_type:'extension',status:'pending',reason:'More time',created_at:'2025-10-03T12:00:00Z',messages:[{details:{kind:'request_opened'},files:[{id:file,filename:'site.PNG',download_url:'javascript:bad()'},{id:'44444444-4444-4444-8444-444444444444',filename:'plan.pdf'},{id:'55555555-5555-4555-8555-555555555555',filename:'unsafe.svg'}]}]};
 const api={requestDetail:async()=>record,taskDetail:async()=>{calls.push(['task-detail']);return current},history:async()=>({items:[]}),tasks:async()=>({items:[current]}),participants:async()=>[{id:'hq-org',name:'Headquarters'}],createChange:async(...args)=>{calls.push(['create',...args]);return record},changeRequests:async()=>({items:[record]})};
 const dialog=(title,html,options={})=>{
  const controls=Object.fromEntries(['task','org','kind','start','finish','work','reason','files'].map(name=>[name,{value:({task,org:'hq-org',kind:'extension'})[name]||'',files:[],disabled:false}]));
  const alert={textContent:''},controlsById=new Map();for(const [,id]of html.matchAll(/id="([^"]+)"/g))controlsById.set(id,{textContent:'',hidden:false});
  const form={elements:controls,isConnected:true,querySelector:selector=>selector==='[role=alert]'?alert:{disabled:false}};
  const photos=[...html.matchAll(/data-request-photo="([^"]+)"/g)].map(([,id])=>({dataset:{requestPhoto:id},closest:()=>({dataset:{},querySelector:()=>({textContent:''})})}));
  const d={title,html,form,photos,options,buttons:controlsById,el:{isConnected:true,querySelector(selector){if(selector==='form')return form;if(selector.startsWith('#'))return controlsById.get(selector.slice(1))||null;return{hidden:false}},querySelectorAll:selector=>selector==='[data-request-photo]'?photos:[]},close(){d.el.isConnected=false;form.isConnected=false;options.onClose?.()}};
  if(html.includes('name="kind"')&&/name="kind"[^>]*disabled/.test(html))controls.kind.disabled=true;
  if(html.includes('name="task"')&&/name="task"[^>]*disabled/.test(html))controls.task.disabled=true;
  dialogs.push(d);return d;
 };
 const env={window:{ALOHA:{esc:value=>String(value??'').replaceAll('<','&lt;')},DemoUI:{dialog},AWSView:{baseline:()=>({start:current.planned_start,finish:current.planned_finish})},ProjectPhotoLoader:{create(){calls.push(['loader']);return{bind(img,scope){calls.push(['preview',scope]);},dispose(){closes++}}}}},Intl,Map,Error,crypto:{randomUUID:()=> 'new-request'},setTimeout};
 env.AWSView=env.window.AWSView;vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../dist/aws-actions.js'),'utf8'),env);
 const actions=env.window.AWSActions({api,site:{code:'las-vegas',role,name:'Las Vegas',timezone:'UTC'},session:{schedule_id:'schedule'},actor,refresh:async()=>{},onError:error=>errors.push(error.message)});
 return{actions,api,calls,dialogs,errors,record,get closes(){return closes}};
}
test('request raster attachments use scoped previews and close disposes their loader',async()=>{
 const h=harness();await h.actions.thread(request);const d=h.dialogs[0];assert.match(d.html,/data-request-photo=/);assert.equal(d.photos.length,1);assert.doesNotMatch(d.html,/javascript:bad/);assert.match(d.html,/plan\.pdf/);assert.match(d.html,/unsafe\.svg/);
 assert.equal(h.calls.filter(c=>c[0]==='preview').length,1);assert.deepEqual(JSON.parse(JSON.stringify(h.calls.find(c=>c[0]==='preview')[1])),{site:'las-vegas',id:file});d.close();assert.equal(h.closes,1);assert.deepEqual(h.errors,[]);
});
test('field request detail opens a fixed-task extension form and submits without applying a plan',async()=>{
 const h=harness();await h.actions.thread(request);const button=h.dialogs[0].buttons.get('request-extension');assert.ok(button);await button.onclick();const d=h.dialogs[1];assert.equal(d.form.elements.task.value,task);assert.equal(d.form.elements.task.disabled,true);assert.equal(d.form.elements.kind.disabled,true);d.form.elements.finish.value='2025-10-07';d.form.elements.reason.value='Need another inspection';await d.form.onsubmit({preventDefault(){},submitter:{disabled:false}});
 const created=h.calls.find(c=>c[0]==='create');assert.deepEqual(created.slice(1,4),['las-vegas','schedule',task]);assert.equal(created[4].request_type,'extension');assert.equal(created[4].proposed_finish,'2025-10-07');assert.equal(created[4].expected_finish,'2025-09-30');assert.equal(h.calls.some(c=>/apply|decide/.test(c[0])),false);assert.deepEqual(h.errors,[]);
});
test('request list offers field extension entry while HQ and mismatched roles keep their boundaries',async()=>{
 const h=harness();await h.actions.requestList();assert.ok(h.dialogs[0].buttons.has('change-extension'));await h.dialogs[0].buttons.get('change-extension').onclick();assert.equal(h.dialogs[1].form.elements.kind.disabled,true);assert.equal(h.dialogs[1].form.elements.task.disabled,false);
 for(const args of [['hq','hq'],['field','hq'],['viewer','viewer']]){const other=harness(...args);await other.actions.thread(request);assert.equal(other.dialogs[0].buttons.has('request-extension'),false)}
});
