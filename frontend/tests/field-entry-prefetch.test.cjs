const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=process.env.ALOHA_FIELD_TEST_SOURCE
  ? path.resolve(process.env.ALOHA_FIELD_TEST_SOURCE)
  : path.join(__dirname,'../src/pages/field-api.js');
const FieldAPI=require(source);
const photo=id=>({id,kind:'photo'});
const task=(id,status,files)=>({id,status,latest_submission:{files}});
const tick=async()=>{for(let i=0;i<8;i++)await Promise.resolve()};
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no});return {promise,resolve,reject}}

test('entry IDs prioritize action tasks, retain order, deduplicate and exclude non-photos',()=>{
  const tasks=[task('normal','planned',[photo('normal-a'),photo('shared'),{id:'pdf',kind:'report_pdf'}]),
    task('rejected','rejected',[photo('rejected-a'),photo('shared')]),
    task('accepted','accepted',[photo('normal-b')]),
    task('handoff','field_confirmation_required',[photo('handoff-a'),photo('rejected-a')]),
    {id:'unsubmitted',status:'planned',latest_submission:null}];
  assert.deepEqual(FieldAPI.entryPhotoIds(tasks),['rejected-a','shared','handoff-a','normal-a','normal-b']);
  assert.deepEqual(tasks.map(t=>t.id),['normal','rejected','accepted','handoff','unsubmitted']);
});

test('entry IDs default to six unique photos and accept a smaller explicit limit',()=>{
  const tasks=[task('normal','accepted',Array.from({length:8},(_,i)=>photo('normal-'+i))),
    task('urgent','rejected',[photo('urgent')])];
  assert.deepEqual(FieldAPI.entryPhotoIds(tasks),['urgent','normal-0','normal-1','normal-2','normal-3','normal-4']);
  assert.deepEqual(FieldAPI.entryPhotoIds(tasks,2),['urgent','normal-0']);
});

test('entry preparation requests preview URLs once and reports mixed outcomes without throwing',async()=>{
  const calls=[],one=deferred(),two=deferred();
  const loader={url:(site,id,options)=>{calls.push({site,id,options});return id==='a'?one.promise:two.promise}};
  const done=FieldAPI.prepareEntryPhotos(loader,'brea',[task('t','planned',[photo('a'),photo('b'),photo('a')])]);
  assert.deepEqual(calls,[{site:'brea',id:'a',options:{original:false}},{site:'brea',id:'b',options:{original:false}}]);
  one.resolve('blob:preview-a');two.reject(Error('preview unavailable'));
  assert.deepEqual(await done,{requested:2,ready:1,failed:1});
});

test('inactive entry preparation returns null without requesting a file',async()=>{
  let calls=0;
  const loader={url:async()=>{calls++;throw Error('should not request')}};
  assert.equal(await FieldAPI.prepareEntryPhotos(loader,'brea',[task('t','planned',[photo('a')])],{active:()=>false}),null);
  assert.equal(calls,0);
});

test('entry preparation discards results when the context changes while files are pending',async()=>{
  let active=true;const pending=deferred();
  const done=FieldAPI.prepareEntryPhotos({url:()=>pending.promise},'brea',[task('t','planned',[photo('a')])],{active:()=>active});
  active=false;pending.reject(Error('obsolete request'));
  assert.equal(await done,null);
});

test('an entry with no submitted photos completes without requests',async()=>{
  let calls=0;
  const result=await FieldAPI.prepareEntryPhotos({url:async()=>{calls++;}},'brea',[
    {id:'empty',status:'planned',latest_submission:null},task('attachment','accepted',[{id:'notes',kind:'attachment'}])]);
  assert.deepEqual(result,{requested:0,ready:0,failed:0});assert.equal(calls,0);
});

function realLoader(){
  const calls=[],made=[],revoked=[];let running=0,maxRunning=0;
  const sandbox={module:{exports:{}},AbortController,DOMException,Event,
    document:{visibilityState:'visible',addEventListener(){},removeEventListener(){}},
    URL:{createObjectURL:blob=>{const url='blob:'+blob.name;made.push(url);return url},revokeObjectURL:url=>revoked.push(url)},
    setTimeout,clearTimeout,requestIdleCallback:()=>1,cancelIdleCallback(){}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/photo-loader.js'),'utf8'),sandbox);
  const api={file:(site,id,options)=>new Promise((resolve,reject)=>{
    running++;maxRunning=Math.max(maxRunning,running);let settled=false;
    const finish=(fn,value)=>{if(settled)return;settled=true;running--;fn(value)};
    const call={site,id,options,resolve:()=>finish(resolve,{name:site+'-'+id}),reject:error=>finish(reject,error)};
    calls.push(call);options.signal.addEventListener('abort',()=>call.reject(new DOMException('Cancelled','AbortError')),{once:true});
  })};
  return {loader:sandbox.module.exports.create({api}),calls,made,revoked,maxRunning:()=>maxRunning};
}

test('real photo queue fetches only previews with two requests at once and reuses ready files',async()=>{
  const h=realLoader();
  try{
    const done=FieldAPI.prepareEntryPhotos(h.loader,'las-vegas',[task('t','rejected',['a','b','c','d'].map(photo))]);
    await tick();assert.equal(h.calls.length,2);assert.equal(h.maxRunning(),2);
    h.calls[0].resolve();h.calls[1].reject(Error('one unavailable preview'));
    await tick();assert.equal(h.calls.length,4);assert.equal(h.maxRunning(),2);
    h.calls[2].resolve();h.calls[3].resolve();
    assert.deepEqual(await done,{requested:4,ready:3,failed:1});
    assert.ok(h.calls.every(c=>c.site==='las-vegas'&&c.options.preview===true));
    assert.equal(h.calls.filter(c=>c.options.preview===false).length,0);
    assert.equal(await h.loader.url('las-vegas','a',{original:false}),'blob:las-vegas-a');
    h.loader.reset('same-context-task-change',true);
    assert.equal(await h.loader.url('las-vegas','a',{original:false}),'blob:las-vegas-a');
    assert.equal(h.calls.length,4,'a ready preview is reused after entry and a retained reset');
  }finally{h.loader.dispose()}
});

test('real photo queue cancels obsolete entry work when the page context resets',async()=>{
  const h=realLoader();let active=true;
  try{
    const done=FieldAPI.prepareEntryPhotos(h.loader,'brea',[task('t','planned',['a','b','c','d'].map(photo))],{active:()=>active});
    await tick();assert.equal(h.calls.length,2);
    active=false;h.loader.reset('another-site',true);
    assert.equal(await done,null);await tick();
    assert.equal(h.calls.length,2,'obsolete queued previews cannot start after reset');
    assert.ok(h.calls.every(c=>c.options.signal.aborted&&c.options.preview===true));
  }finally{h.loader.dispose()}
});
