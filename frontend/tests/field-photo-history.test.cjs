const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const source=process.env.ALOHA_FIELD_TEST_SOURCE
  ? path.resolve(process.env.ALOHA_FIELD_TEST_SOURCE)
  : path.join(__dirname,'../src/pages/field-api.js');
const FieldAPI=require(source);
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const formatDate=value=>String(value);
const events=Array.from({length:205},(_,i)=>({id:'event-'+i}));
const code='las-vegas',schedule='schedule-a',task='task-a';
const taskPath='/sites/las-vegas/schedules/schedule-a/tasks/task-a';
function deferred(){let resolve;const promise=new Promise(done=>{resolve=done});return {promise,resolve}}

test('submission and resubmission retain their own photo files and exclude attachments',()=>{
  const first={id:'photo-first',kind:'photo'},second={id:'photo-second',kind:'photo'},third={id:'photo-third',kind:'photo'};
  const attachment={id:'notes',kind:'attachment'};
  assert.deepEqual(FieldAPI.submissionPhotos({event_type:'submission',files:[first,attachment]}),[first]);
  assert.deepEqual(FieldAPI.submissionPhotos({event_type:'resubmission',files:[second,attachment,third]}),[second,third]);
});

test('other event types and absent photos cannot become submission evidence',()=>{
  for(const event of [null,{}, {event_type:'submission'},
    {event_type:'submission',files:[{id:'pdf',kind:'report_pdf'}]},
    {event_type:'review_reject',files:[{id:'private-photo',kind:'photo'}]},
    {event_type:'message',files:[{id:'request-photo',kind:'photo'}]}]){
    assert.deepEqual(FieldAPI.submissionPhotos(event),[]);
    assert.equal(FieldAPI.renderPhotoEvidence(event,esc,formatDate),'');
  }
});

test('resubmission renders both photos with file targets and submission metadata',()=>{
  const event={event_type:'resubmission',occurred_at:'2025-02-19T10:00:00Z',body:'Remaining work reported',
    details:{attempt:7,progress_percent:63.5,captured_at:'2025-02-18T09:00:00Z'},
    files:[{id:'photo-second',kind:'photo'},{id:'notes',kind:'attachment'},{id:'photo-third',kind:'photo'}]};
  const html=FieldAPI.renderPhotoEvidence(event,esc,formatDate),text=html.replace(/<[^>]*>/g,' ');
  assert.match(html,/<figure\b/);assert.equal((html.match(/<img\b/g)||[]).length,2);
  assert.ok((html.match(/<button\b/g)||[]).length>=2);
  assert.match(html,/data-evidence-file=["']photo-second["']/);
  assert.match(html,/data-evidence-file=["']photo-third["']/);
  assert.doesNotMatch(html,/data-evidence-file=["']notes["']/);
  assert.match(text,/\b7\b/);assert.ok(text.includes('63.5'));
  assert.ok(text.includes('2025-02-18T09:00:00Z'));assert.ok(text.includes('2025-02-19T10:00:00Z'));
  assert.ok(text.includes('Remaining work reported'));
});

test('evidence body and file attributes escape markup rather than executing it',()=>{
  const body='<img src=x onerror="boom()"> & <script>bad()</script>',file='photo" onclick="bad()<';
  const html=FieldAPI.renderPhotoEvidence({event_type:'submission',body,
    occurred_at:'2025-02-19',details:{attempt:1,progress_percent:100,captured_at:'2025-02-18'},
    files:[{id:file,kind:'photo'}]},esc,formatDate);
  assert.ok(html.includes(esc(body)));assert.ok(html.includes(esc(file)));
  assert.doesNotMatch(html,/<script>bad\(\)<\/script>|<img src=x|\s+onclick="bad\(\)/);
});

test('history loads every page using the selected site, schedule and accumulated offset',async()=>{
  const calls=[];
  const api={history:async(...args)=>{calls.push(['history',...args]);return {items:events.slice(0,100),total:205}},
    task:(...args)=>{assert.deepEqual(args,[code,schedule,task]);return taskPath},
    request:async url=>{calls.push(['request',url]);return url.endsWith('offset=100')
      ? {items:events.slice(100,200),total:205} : {items:events.slice(200),total:205}}};
  const result=await FieldAPI.history(api,code,schedule,task);
  assert.deepEqual(result.items,events);assert.equal(result.total,205);
  assert.deepEqual(calls,[['history',code,schedule,task],
    ['request',taskPath+'/history?limit=100&offset=100'],['request',taskPath+'/history?limit=100&offset=200']]);
});

test('offset uses the number returned rather than assuming a full 100-row page',async()=>{
  const urls=[];
  const api={history:async()=>({items:events.slice(0,2),total:5}),task:()=>taskPath,
    request:async url=>{urls.push(url);return {items:events.slice(2,5),total:5}}};
  const result=await FieldAPI.history(api,code,schedule,task);
  assert.deepEqual(result.items,events.slice(0,5));assert.equal(result.total,5);
  assert.deepEqual(urls,[taskPath+'/history?limit=100&offset=2']);
});

test('empty history finishes without an extra request',async()=>{
  let extra=0;
  const result=await FieldAPI.history({history:async()=>({items:[],total:0}),
    request:async()=>{extra++;throw Error('unexpected next page')}},code,schedule,task);
  assert.deepEqual(result,{items:[],total:0});assert.equal(extra,0);
});

test('an empty first page before the advertised total fails',async()=>{
  let extra=0;
  const api={history:async()=>({items:[],total:1}),task:()=>taskPath,
    request:async()=>{extra++;return {items:events.slice(0,1),total:1}}};
  await assert.rejects(FieldAPI.history(api,code,schedule,task),Error);assert.equal(extra,0);
});

test('an empty later page before total fails instead of silently truncating evidence',async()=>{
  let extra=0;
  const api={history:async()=>({items:events.slice(0,100),total:101}),task:()=>taskPath,
    request:async()=>({items:extra++===0?[]:events.slice(100,101),total:101})};
  await assert.rejects(FieldAPI.history(api,code,schedule,task),Error);assert.equal(extra,1);
});

test('an inactive context returns null without fetching more pages',async()=>{
  let extra=0;
  const api={history:async()=>({items:events.slice(0,100),total:205}),task:()=>taskPath,
    request:async()=>{extra++;throw Error('inactive context fetched another page')}};
  assert.equal(await FieldAPI.history(api,code,schedule,task,{active:()=>false}),null);
  assert.equal(extra,0);
});

test('leaving the task while the first page is pending prevents another page',async()=>{
  const pending=deferred();let active=true,first=0,extra=0;
  const api={history:(...args)=>{assert.deepEqual(args,[code,schedule,task]);first++;return pending.promise},
    task:()=>taskPath,request:async()=>{extra++;throw Error('stale task fetched another page')}};
  const done=FieldAPI.history(api,code,schedule,task,{active:()=>active});assert.equal(first,1);
  active=false;pending.resolve({items:events.slice(0,100),total:205});
  assert.equal(await done,null);assert.equal(extra,0);
});

test('leaving during the second page prevents a third page and discards partial results',async()=>{
  const pending=deferred();let active=true,extra=0;
  const api={history:async()=>({items:events.slice(0,100),total:205}),task:()=>taskPath,
    request:url=>{extra++;assert.equal(url,taskPath+'/history?limit=100&offset=100');return pending.promise}};
  const done=FieldAPI.history(api,code,schedule,task,{active:()=>active});
  for(let i=0;i<8&&extra===0;i++)await Promise.resolve();assert.equal(extra,1);
  active=false;pending.resolve({items:events.slice(100,200),total:205});
  assert.equal(await done,null);assert.equal(extra,1);
});
