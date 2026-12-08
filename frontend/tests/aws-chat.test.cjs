const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const M=require('../src/aws-chat-model.js');
const wall={id:'uuid-wall',source_task_id:'45',task_name:'Drywall Installation',status:'observation_review_pending',planned_start:'2025-02-17',planned_finish:'2025-02-24',observations:[{target_key:'wall',view_key:'W01',status:'observed',installed_ratio:.9717,observation_date:'2025-02-21'},{target_key:'wall',view_key:'W02',status:'failed',installed_ratio:0,hold_reason:'가림',observation_date:'2025-02-21'}]};
const ceiling={...wall,id:'uuid-ceiling',source_task_id:'46',task_name:'Ceiling installation',observations:[{target_key:'ceiling',view_key:'C01',status:'observed',installed_ratio:0,observation_date:'2025-02-14'}]};
const floor={...wall,id:'uuid-floor',source_task_id:'47',task_name:'Flooring',status:'review_pending',observations:[],latest_submission:{details:{progress_percent:75,captured_at:'2025-02-21T10:00:00'},files:[]}};
const missing={...wall,id:'missing',task_name:'Lighting <script>alert(1)</script>',observations:[],status:'planned'};
let calls=[];
const ctx={ready:true,connected:true,week:7,start:'2025-02-17',role:'hq',site:{code:'authorized-site'},schedule:'schedule',api:{tasks:async(...args)=>{calls.push(args);return {items:args[2]==='2025-02-24'?[]:[wall,ceiling,floor,missing]}},changeRequests:async()=>({items:[{id:'req',task_id:'uuid-wall',task_name:'Drywall Installation',source_task_id:'45',status:'accepted',proposed_finish:'2025-02-25',reason:'검사 <img src=x onerror=alert(1)>'}]})}};
async function sourcePhotoLifecycle(){
 const vm=require('node:vm');
 class Element{
  constructor(tag){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.events={};this.isConnected=true;this.classList={add(){}};}
  set innerHTML(value){this.html=value;this.children.forEach(node=>node.disconnect());this.children=[];}
  disconnect(){this.isConnected=false;this.children.forEach(node=>node.disconnect());}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children.forEach(node=>node.disconnect());this.children=nodes;}
  insertAdjacentHTML(){this.photos=new Element('div');this.append(this.photos);}
  querySelector(selector){return selector==='.chat-source-photos'?this.photos:null;}
  setAttribute(name,value){this.attributes[name]=value;}
  removeAttribute(name){delete this.attributes[name];}
  addEventListener(name,fn){this.events[name]=fn;}
 }
 const bindings=[],resets=[],originals=[],revoked=[],dialogs=[];
 let disposed=0,fileCalls=0;
 const loader={bind:(img,options)=>{const binding={img,options,unbound:false};bindings.push(binding);return ()=>{binding.unbound=true}},
  reset:scope=>resets.push(scope),dispose:()=>disposed++,url:(...args)=>new Promise((resolve,reject)=>originals.push({args,resolve,reject}))};
 const record={type:'manager_submission',site_code:'site',schedule_id:'schedule',task_id:'task',record_id:'submission'};
 const api={taskSource:async(site,schedule,task,type,id)=>({site_code:site,schedule_id:schedule,task_id:task,record_id:id,
  submission:{attempt:1,photo_ids:['photo-1','photo-2']}}),file:async()=>{fileCalls++;return {pdf:true}}};
 let english=false;
 const sandbox={M:{esc:value=>String(value??'')},stamp:value=>value,sourceDialog:null,
  en:()=>english,local:(ko,en)=>english?en:ko,document:{createElement:tag=>new Element(tag)},
  ProjectPhotoLoader:{create:options=>{assert.equal(options.api,api);return loader}},
  URL:{createObjectURL:()=> 'blob:pdf',revokeObjectURL:url=>revoked.push(url)},DemoUI:{dialog:(title,_body,options)=>{
   const content=new Element('div'),select=new Element('select'),el=new Element('div');el.append(content,select);
   el.querySelector=selector=>selector==='.chat-source-content'?content:selector==='.chat-source-picker select'?select:null;
   const dialog={el,content,select,title,close:()=>{el.disconnect();options.onClose()}};dialogs.push(dialog);return dialog;
  }}};
 const source=fs.readFileSync(path.join(__dirname,'../src/aws-chat.js'),'utf8');
 vm.createContext(sandbox);vm.runInContext(source.slice(source.indexOf('  const sourceLabels='),source.indexOf('  function render(')),sandbox);
 const settle=()=>new Promise(resolve=>setImmediate(resolve));
 sandbox.openSources([record,{...record,record_id:'second-submission'}],{api});await settle();
 const dialog=dialogs[0];
 assert.equal(bindings.length,2,'source photos bind thumbnails without fetching originals');
 assert.equal(fileCalls,0,'photo cards must not call the original file API');assert.equal(originals.length,0);
 assert.equal(bindings[0].options.site,'site');assert.equal(bindings[0].options.id,'photo-1');
 assert.equal(bindings[0].options.scope,resets[0]);
 const item=dialog.content.photos.children[0],button=item.children.find(node=>node.tagName==='button');
 assert(button,'each photo needs a keyboard-accessible original button');
 const opened=button.onclick();assert.equal(originals.length,1);assert.equal(originals[0].args[2].original,true);
 assert.equal(button.disabled,true);assert.equal(item.attributes['aria-busy'],'true');
 originals[0].resolve('blob:original');await opened;
 assert.equal(bindings[0].img.src,'blob:original');assert.equal(bindings[0].unbound,true);
 const oldImage=bindings[1].img,secondButton=dialog.content.photos.children[1].children.find(node=>node.tagName==='button');
 const failed=secondButton.onclick();originals[1].reject(Error('offline'));await failed;
 assert.equal(secondButton.disabled,false,'an original fetch failure remains retryable');
 assert.equal(dialog.content.photos.children[1].attributes['aria-busy'],undefined);
 const pending=secondButton.onclick();dialog.select.value='1';dialog.select.onchange();await settle();
 assert.equal(resets.length,2,'changing the source cancels the previous photo scope');
 originals[2].resolve('blob:stale');await pending;assert.notEqual(oldImage.src,'blob:stale');
 const closingButton=dialog.content.photos.children[0].children.find(node=>node.tagName==='button'),closingImage=bindings[2].img;
 const closing=closingButton.onclick();
 dialog.close();assert.equal(disposed,1,'closing the dialog disposes photo downloads and URLs');
 originals[3].resolve('blob:closed');await closing;assert.notEqual(closingImage.src,'blob:closed');
 sandbox.openSources([{type:'report_pdf',site_code:'site',record_id:'pdf',week_start:'2025-02-17',revision:1}],{api});await settle();
 assert.equal(fileCalls,1,'PDF sources retain their original file path');
 assert.equal(dialogs[1].content.children[0].href,'blob:pdf');dialogs[1].close();assert.deepEqual(revoked,['blob:pdf']);
 english=true;
 sandbox.openSources([{type:'schedule_pdf',site_code:'site',schedule_id:'schedule',record_id:'original'}],{api});await settle();
 assert.equal(dialogs[2].title,'View sources');
 assert.equal(dialogs[2].content.children[0].textContent,'Open original schedule PDF');
 assert.equal(dialogs[2].content.children[0].href,'blob:pdf');
 dialogs[2].close();
}
(async()=>{
 let a=(await M.answer(ctx,'벽 진행률')).html;assert(a.includes('97.17%'));assert(a.includes('W02: 관측값 없음'));assert(!a.includes('W02: 0%'));assert(!a.includes('Flooring'));assert(a.includes('task=uuid-wall'));
 a=(await M.answer(ctx,'천장 진행률')).html;assert(a.includes('0%'));assert(a.includes('이전 관측'));assert(!a.includes('97.17%'));
 a=(await M.answer(ctx,'바닥 진행률')).html;assert(a.includes('현장 제출: 75%'));assert(!a.includes('AI 관측 wall'));
 a=(await M.answer(ctx,'벽 천장 바닥 진행률')).html;for(const name of ['Drywall Installation','Ceiling installation','Flooring'])assert(a.includes(name));
 a=(await M.answer(ctx,'ID 999 진행률')).html;assert(a.includes('일치하는 작업이 없습니다'));
 a=(await M.answer(ctx,'이번 주 검토할 작업')).html;assert(a.includes('작업 4건'));assert(a.includes('&lt;script&gt;'));assert(!a.includes('<script>'));assert(a.includes('관측값·현장 제출이 없습니다'));
 a=(await M.answer(ctx,'Drywall Installation')).html;assert(a.includes('97.17%'));assert(!a.includes('Flooring'));
 a=(await M.answer(ctx,'다음 주 할 일')).html;assert.equal(calls.at(-1)[2],'2025-02-24');assert(a.includes('제8주'));assert(a.includes('0건'));
 a=(await M.answer(ctx,'추가 기간 요청')).html;assert(a.includes('승인 · 일정 적용 전'));assert(!a.includes('<img'));assert(a.includes('&lt;img'));
 assert.equal(calls[0][0],'authorized-site');assert.equal(calls[0][1],'schedule');
 a=(await M.answer({...ctx,connected:false},'이번 주 작업')).html;assert(a.includes('연결되지 않았습니다'));assert(!a.includes('Drywall'));
 a=(await M.answer({...ctx,ready:false},'이번 주 작업')).html;assert(a.includes('연결 상태'));
 const dated={latest_submission:{details:{progress_percent:75,captured_at:'2025-02-22T01:00:00Z'}}};
 assert(M.progress(dated,{site:{timezone:'America/Los_Angeles'}}).includes('2025-02-21'));
 assert(M.progress(dated,{site:{timezone:'Asia/Seoul'}}).includes('2025-02-22'));
 a=(await M.answer(ctx,'기간 연장 승인해')).html;assert(a.includes('해당 화면의 버튼'));
 await assert.rejects(M.answer({...ctx,api:{tasks:async()=>{throw Error('offline')}}},'이번 주 작업'),/offline/);
 assert(M.taskLink({...ctx,role:'field'},floor).startsWith('02-field-submission.html?mode=aws&week=7&task=uuid-floor'));
 for(const page of ['index','00-site-overview','01-hq-review','02-field-submission','03-weekly-report']){
  const html=fs.readFileSync(path.join(__dirname,'../dist/aws-'+page+'.html'),'utf8');
  assert(html.includes('id="chat-launcher"'));assert(html.includes('id="chat-widget"'));assert(html.includes('src="aws-chat.js?v='));assert(!/src="(?:chat|store)\.js["?]/.test(html));
 }
 await sourcePhotoLifecycle();
 console.log('PASS: live chat sources, thumbnail/detail lifecycle, PDF links, missing/held values, dates, task/site/week scope, escaping and all five pages');
})().catch(e=>{console.error(e);process.exitCode=1});
