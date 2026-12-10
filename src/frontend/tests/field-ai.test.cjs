const test=require('node:test'),assert=require('node:assert/strict');
const F=require('../src/field-ai.js');
const task={id:'task',processing_route:'ai',surface_type:'ceiling',planned_start:'2053-10-01',planned_finish:'2053-10-09'};
const home={period_start:'2053-09-29',period_finish:'2053-10-05'};
const row=(date='2053-10-03',extra={})=>({daily_record_id:date,observation_date:date,captured_at:date+'T18:00:00Z',analyzed_at:'2054-12-08T10:00:00Z',display_phase:'official',selected_candidate_is_official:true,review_state:'auto_valid',selected_photo_download_url:'/api/v1/sites/site-a/files/photo-'+date,surface_measurements:[{surface:'ceiling',effective_installed_fraction:.625,held:false}],...extra});

test('latest photo follows observation date, not later analysis time, without mutating history',()=>{
 const items=[row('2053-10-02',{analyzed_at:'2054-12-09T12:00:00Z'}),row()];const before=JSON.stringify(items);
 const result=F.latest(task,items,F.range(task,home));
 assert.equal(result.photoId,'photo-2053-10-03');assert.equal(result.measurements[0].fraction,.625);assert.equal(JSON.stringify(items),before);
});
test('future weeks, pre-start and beyond progress reference are excluded',()=>{
 const context=F.range({...task,ai_review:{progress_reference_date:'2053-10-03'}},home);
 assert.equal(context.end,'2053-10-03');assert.equal(F.latest(task,[row('2053-10-06'),row('2053-09-30')],context),null);
 assert.equal(F.latest(task,[row('2053-10-04'),row('2053-10-02')],context).date,'2053-10-02');
});
test('rejected, held, provisional, expired and comparison-only rows never replace valid evidence',()=>{
 for(const bad of [{review_state:'rejected'},{display_phase:'provisional'},{selected_candidate_is_official:false},{comparison_only:true},{pre_task_comparison:true},{comparison_unavailable_reason:'retention_expired'},{surface_measurements:[{surface:'ceiling',effective_installed_fraction:null}]},{surface_measurements:[{surface:'ceiling',effective_installed_fraction:.9,held:true}]}]){
  assert.equal(F.latest(task,[row('2053-10-03',bad),row('2053-10-02')],F.range(task,home)).date,'2053-10-02');
 }
});
test('surface identity and fraction types are strict and zero is a real measurement',()=>{
 for(const value of [null,undefined,NaN,Infinity,'0.9',true,-.1,1.1])assert.equal(F.latest(task,[row(undefined,{surface_measurements:[{surface:'ceiling',effective_installed_fraction:value}]})],F.range(task,home)),null);
 assert.equal(F.latest(task,[row(undefined,{surface_measurements:[{surface:'wall',effective_installed_fraction:.9}]})],F.range(task,home)),null);
 assert.equal(F.latest(task,[row(undefined,{surface_measurements:[{surface:'ceiling',effective_installed_fraction:0}]})],F.range(task,home)).measurements[0].fraction,0);
});
test('ROI values stay separate and never use unrelated surface values',()=>{
 const result=F.latest(task,[row(undefined,{surface_measurements:[],comparison_measurements:[{surface_type:'ceiling',target_key:'roi-a',effective_installed_fraction:.4},{surface_type:'ceiling',target_key:'roi-b',effective_installed_fraction:.7},{surface_type:'wall',target_key:'wrong',effective_installed_fraction:1}]})],F.range(task,home));
 assert.deepEqual(result.measurements.map(m=>m.fraction),[.4,.7]);assert.equal(result.measurements[0].scope,'roi');
});
test('an older surface summary never clips a newer valid ROI observation',()=>{
 const context=F.range({...task,ai_review:{official_verified:true,observation_date:'2053-10-02',progress_reference_date:'2053-10-05'}},home);
 assert.equal(context.end,'2053-10-05');
 const selected=F.latest(task,[row('2053-10-03',{surface_measurements:[],comparison_measurements:[{surface_type:'ceiling',target_key:'roi',effective_installed_fraction:.8}]})],context);
 assert.equal(selected.date,'2053-10-03');
});
test('read only loader scopes every page and searches earlier windows when recent data is invalid',async()=>{
 const calls=[];const longTask={...task,planned_start:'2053-08-01'};
 const api={dailyRecords:async(code,filter)=>{calls.push({code,filter});return filter.date_from==='2053-09-05'?{items:[row('2053-10-03',{review_state:'rejected'})],total:1}:{items:[row('2053-09-02')],total:1}}};
 const result=await F.load(api,'site-a','schedule',longTask,home);
 assert.equal(result.date,'2053-09-02');assert.equal(calls.length,2);
 for(const {code,filter} of calls){assert.equal(code,'site-a');assert.equal(filter.task_id,'task');assert.equal(filter.schedule_id,'schedule');assert.equal(filter.include_comparison,true);assert.ok(filter.date_to<='2053-10-05');}
});
test('paging and stale response checks prevent incomplete or wrong-task display',async()=>{
 let active=true,calls=0;
 const api={dailyRecords:async()=>{calls++;active=false;return {items:[row()],total:1}}};
 assert.equal(await F.load(api,'site','schedule',task,home,{active:()=>active}),null);assert.equal(calls,1);
 await assert.rejects(F.load({dailyRecords:async()=>({items:[],total:1})},'site','schedule',task,home),/incomplete/);
 const filters=[];const result=await F.load({dailyRecords:async(c,f)=>{filters.push(f);return f.offset?{items:[row()],total:2}:{items:[row('2053-10-02')],total:2}}},'site','schedule',task,home);
 assert.equal(result.date,'2053-10-03');assert.equal(filters[1].offset,1);
});
test('card escapes metadata and labels surface installation separately from task progress',()=>{
 const model=F.latest(task,[row()],F.range(task,home));const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
 const html=F.markup({...model,photoId:'" onclick="bad'},esc,s=>s);
 assert.match(html,/62\.50%/);assert.match(html,/표면 설치율/);assert.match(html,/최신 AI 관측 사진/);assert.match(html,/&quot; onclick=&quot;bad/);assert.doesNotMatch(html,/작업 진행률 91/);
});
