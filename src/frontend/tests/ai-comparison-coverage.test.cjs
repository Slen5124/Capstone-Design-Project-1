'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=process.env.CANDIDATE||path.resolve(__dirname,'../dist');
const source=fs.readFileSync(path.join(root,'pages/aws-native.js'),'utf8');
const helpers=source.slice(source.indexOf('  const dailyId='),source.indexOf('\n  function photoFor('));
const uuid=n=>'10000000-0000-4000-8000-'+String(n).padStart(12,'0');
const task=(surface='wall')=>({id:uuid(1),source_task_id:'45',task_name:'Surface installation',
  processing_route:'ai',surface_type:surface,status:'ai_observing',planned_start:'2025-09-29',
  planned_finish:'2025-10-09',observations:[],handoffs:[],ai_review:{progress_reference_date:'2025-10-03'}});
const measurements=(surface,value)=>({[surface]:{installed_fraction:value,original_installed_fraction:value,
  effective_installed_fraction:value,status:'estimated',held:false,reasons:[],overlay_file_id:uuid(30)}});
function daily(day,{surface='wall',value=.91,context='camera-main:model-current',roi=[],semantic=true}={}){
  const n=Number(day.slice(-2));
  return {daily_record_id:uuid(100+n),selected_candidate_id:uuid(200+n),selection_version:1,
    raw_result_sha256:'a'.repeat(64),observation_date:day,captured_at:day+'T19:00:00Z',
    analyzed_at:day+'T19:02:00Z',comparison_context_key:context,display_phase:'official',
    selected_candidate_is_official:true,review_state:'auto_valid',can_review:true,
    selected_photo_download_url:'/api/v1/sites/brea/files/'+uuid(300+n),
    surface_measurements:semantic?measurements(surface,value):[],comparison_measurements:roi};
}
const roi=(target,value,surface='wall')=>({measurement_scope:'fixed_target_roi',surface_type:surface,
  target_key:target,original_installed_fraction:value,effective_installed_fraction:value,
  held:false,status:'estimated',baseline_eligible:true,overlay_file_id:uuid(40)});
function harness(role='hq'){
  const context={site:{code:'brea',role,timezone:'America/Los_Angeles'},activeSchedule:uuid(2),
    activeOrigin:'2025-09-01',material:null,start:()=> '2025-09-29',finish:()=> '2025-10-05',
    ganttProgress:()=>({date:'2025-10-03'}),reportText:ko=>ko,esc:v=>String(v??''),short:v=>v,stamp:v=>v,
    figure:(id,label,day)=>'<figure><img data-file="'+id+'"><figcaption>'+label+' '+day+'</figcaption></figure>'};
  vm.createContext(context);vm.runInContext(helpers+'\nglobalThis.helpers={visionCompareGroups,visionDailyPanel,visionSeriesItems:typeof visionSeriesItems===\'function\'?visionSeriesItems:null};',context);
  return {...context.helpers,context};
}
function series(surface='wall'){
  return [{region:surface,location_id:uuid(3),view_key:'front',scope:'surface_aggregate',observations:[
    ['2025-09-29',1],['2025-09-30',3],['2025-10-03',91],
  ].map(([day,value],i)=>({date:day,captured_at:day+'T19:00:00Z',photo_file_id:uuid(400+i),
    values:{'roi-main':value},labels:{'roi-main':'Main target'},official_verified:true,
    selection_state:'finalized',review_state:'auto_valid',candidate_id:uuid(500+i),
    projection_file_id:uuid(600+i),model_version_id:uuid(4),model_fingerprint:'b'.repeat(64),
    mapping_id:uuid(5),roi_fingerprint:'d'.repeat(64),
    overlay_file_id:uuid(700+i),observation_ids:[uuid(800+i)]}))}];
}
function adapted(h,rows,t){
  assert.equal(typeof h.visionSeriesItems,'function','verified report observations need the shared comparison adapter');
  const items=h.visionSeriesItems(rows,t);assert.ok(Array.isArray(items));return items;
}

for(const surface of ['wall','floor'])test(surface+' uses its own latest low baseline and keeps measured decreases',()=>{
  const h=harness(),t=task(surface),items=[['2025-09-29',0],['2025-09-30',.03],['2025-10-01',.8],['2025-10-02',.4],['2025-10-03',.91]]
    .map(([day,value])=>daily(day,{surface,value}));
  const group=h.visionCompareGroups(items,surface,t)[0];
  assert.equal(group.before.day,'2025-09-30');assert.equal(group.after.value,.91);
  assert.equal(group.rows.find(row=>row.day==='2025-10-02').delta,-40);
  assert.match(h.visionDailyPanel(items,'',surface,t),/vision-trend/);
});

test('task-bound ROI-only daily records provide ratios and the same low-baseline trend',()=>{
  const h=harness(),t=task(),items=[daily('2025-09-30',{semantic:false,roi:[roi('roi-main',.03)]}),
    daily('2025-10-03',{semantic:false,roi:[roi('roi-main',.91)]})];
  const groups=h.visionCompareGroups(items,'wall',t);assert.equal(groups.length,1);
  assert.equal(groups[0].before.value,.03);assert.equal(groups[0].after.value,.91);
  const html=h.visionDailyPanel(items,'','wall',t);assert.match(html,/91\.00%/);assert.match(html,/vision-trend/);
});

test('two ROI targets in one image stay separate from each other and semantic surface measurements',()=>{
  const h=harness(),groups=h.visionCompareGroups([daily('2025-10-03',{value:.45,roi:[roi('left',.8),roi('right',.95)]})],'wall',task());
  assert.equal(groups.length,3);assert.deepEqual(Array.from(groups,g=>g.after.value).sort(),[.45,.8,.95]);
});

test('ROI targets from different verified camera/model contexts never form one before-after pair',()=>{
  const h=harness(),groups=h.visionCompareGroups([
    daily('2025-09-30',{semantic:false,context:'camera-a:model-a',roi:[roi('main',.02)]}),
    daily('2025-10-03',{semantic:false,context:'camera-b:model-b',roi:[roi('main',.91)]}),
  ],'wall',task());
  assert.equal(groups.length,2);assert.ok(groups.every(group=>group.before.day===group.after.day));
  assert.deepEqual(Array.from(groups,g=>g.after.value).sort(),[.02,.91]);
});

test('unclassified task does not silently display the ceiling measurement',()=>{
  const h=harness(),t=task(null),d=daily('2025-10-03');d.surface_measurements={...measurements('wall',.02),...measurements('ceiling',.95)};
  assert.equal(h.visionCompareGroups([d],'',t).length,0);
  const html=h.visionDailyPanel([d],'','',t);assert.doesNotMatch(html,/95\.00%/);
});

test('verified formal report observations share the low baseline and remain read-only',()=>{
  const h=harness(),t=task(),items=adapted(h,series(),t),groups=h.visionCompareGroups(items,'wall',t);
  assert.equal(groups.length,1);assert.equal(groups[0].before.day,'2025-09-30');assert.equal(groups[0].after.value,.91);
  assert.ok(items.every(item=>item.can_review!==true),'a display adapter must not create daily decision authority');
  const html=h.visionDailyPanel(items,'','wall',t);assert.match(html,/vision-trend/);assert.match(html,/91\.00%/);
  assert.doesNotMatch(html,/data-daily-reject=/);
});

test('formal observations with missing provenance or a mismatched surface are excluded',()=>{
  const h=harness(),t=task();
  for(const mutate of [
    s=>s[0].observations.forEach(o=>o.official_verified=false),
    s=>s[0].observations.forEach(o=>o.selection_state='collecting'),
    s=>s[0].observations.forEach(o=>delete o.candidate_id),
    s=>s[0].observations.forEach(o=>delete o.projection_file_id),
    s=>s[0].observations.forEach(o=>delete o.model_version_id),
    s=>s[0].observations.forEach(o=>delete o.model_fingerprint),
    s=>delete s[0].location_id,s=>delete s[0].view_key,s=>s[0].region='ceiling',
    s=>s[0].observations.forEach(o=>o.values={}),
  ]){const broken=series();mutate(broken);assert.equal(adapted(h,broken,t).length,0);}
});

test('formal target keys and model identities are not averaged or joined by the fallback adapter',()=>{
  const h=harness(),t=task(),rows=series();rows[0].observations.forEach(o=>o.values={left:3,right:95});
  const extra=series();extra[0].observations.forEach(o=>{o.model_version_id=uuid(9);o.model_fingerprint='c'.repeat(64);});
  const groups=h.visionCompareGroups(adapted(h,[...rows,...extra],t),'wall',t);
  assert.equal(groups.length,3);assert.deepEqual(Array.from(groups,g=>g.after.value).sort(),[.03,.91,.95]);
});

test('old verified rows without mapping and ROI identity retain photos but cannot imply a multi-day comparison',()=>{
  const h=harness(),t=task(),rows=series();rows[0].observations.forEach(o=>{delete o.mapping_id;delete o.roi_fingerprint;});
  const items=adapted(h,rows,t),groups=h.visionCompareGroups(items,'wall',t);
  assert.equal(items.length,3);assert.equal(groups.length,3);
  assert.ok(groups.every(group=>group.before.day===group.after.day));
  assert.ok(items.every(item=>item.can_review!==true));
  const html=h.visionDailyPanel(items,'','wall',t);
  for(const id of [uuid(400),uuid(401),uuid(402)])assert.match(html,new RegExp('data-file="'+id+'"'));
  assert.doesNotMatch(html,/data-daily-reject=/);
});

for(const role of ['field','viewer'])test(role+' gets comparison values without HQ daily review controls',()=>{
  const h=harness(role),d=daily('2025-10-03'),html=h.visionDailyPanel([d],'','wall',task());
  assert.match(html,/91\.00%/);assert.doesNotMatch(html,/data-daily-reject=|id="complete"|id="accept"/);
});

test('HQ retains the existing daily rejection control for an eligible semantic observation',()=>{
  const h=harness(),html=h.visionDailyPanel([daily('2025-10-03')],'','wall',task());assert.match(html,/data-daily-reject=/);
});

test('unrelated nonempty daily data cannot hide verified formal observations in actual task detail',async()=>{
  const h=harness(),t=task(),container={dataset:{},innerHTML:'',setAttribute(){},
    querySelector:()=>({addEventListener(){}}),querySelectorAll:()=>[]};
  const errors=[],calls=[],unrelated=daily('2025-10-03',{surface:'floor',value:.5});
  Object.assign(h.context,{all:[t],selected:t.id,scope:'pending',material:null,generation:1,detailGeneration:0,detailPollTimer:null,
    detailWeek:()=>'',requests:[],analysisView:'analysis',photoFor:()=>null,tone:()=>'',tag:()=>'',sourceChip:()=>'',timeline:()=>'',
    AWSView:require(path.join(root,'aws-view-model.js')),actions:{},link:()=>'',images(){},setTimeout:()=>1,clearTimeout(){},error:e=>errors.push(e),
    api:{taskDetail:async()=>t,history:async()=>({items:[]}),reportInput:async()=>({tasks:[{task_id:t.id,analyses:series()}]}),
      dailyRecords:async(code,filters)=>{calls.push(filters);return {items:[unrelated],total:1};}}});
  vm.runInContext(source.slice(source.indexOf('  async function detail('),source.indexOf('  function review(')),h.context);
  await h.context.detail(t.id,container);
  assert.deepEqual(errors,[]);assert.equal(container.dataset.loaded,'true');assert.ok(calls.length>0);
  assert.match(container.innerHTML,/data-file="10000000-0000-4000-8000-000000000401"/,'latest qualifying formal baseline must remain visible');
  assert.match(container.innerHTML,/91\.00%/);assert.match(container.innerHTML,/vision-trend/);
});
