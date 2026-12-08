'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=process.env.CANDIDATE||path.resolve(__dirname,'../dist');
const page=fs.readFileSync(path.join(root,'pages/aws-native.js'),'utf8');
const block=page.slice(page.indexOf('  const dailyId='),page.indexOf('\n  function photoFor('));
const task={id:'task-ceiling',planned_start:'2025-10-01',planned_finish:'2025-10-09',surface_type:'ceiling',processing_route:'ai',ai_review:{progress_reference_date:'2025-10-03'}};
function row(date,ratio,official=true,key='camera-main'){
 return{daily_record_id:'daily-'+date,candidate_id:'candidate-'+date,raw_result_sha256:'hash-'+date,selection_version:1,observation_date:date,captured_at:date+'T18:55:00Z',analyzed_at:'2026-12-06T01:45:00Z',comparison_context_key:key,display_phase:official?'official':'review_only',selected_candidate_is_official:official,review_state:official?'auto_valid':'not_reviewed',selected_photo_download_url:'/api/v1/sites/las-vegas/files/photo-'+date,surface_measurements:{ceiling:{original_installed_fraction:ratio,effective_installed_fraction:official?ratio:null,status:official?'valid':'held',overlay_file_id:'overlay-'+date,measurement_scope:'semantic_detected_surface_union'}}};
}
function harness(rows=[],origin){
 const calls=[];const c={site:{code:'las-vegas',role:'hq',timezone:'America/Los_Angeles'},activeSchedule:'schedule-lv',material:null,reportText:(ko,en)=>ko,ganttProgress:()=>({date:'2025-10-03',basis:'demo'}),start:()=> '2025-10-06',finish:()=> '2025-10-12',esc:v=>String(v??''),stamp:v=>v,figure:(id,label,date)=>`<figure><img data-file="${id}"><figcaption>${label} ${date||''}</figcaption></figure>`,api:{dailyRecords:async(code,filters)=>{calls.push({code,filters});return{items:rows,total:rows.length}}},Date,URL,URLSearchParams};
 c.activeOrigin=origin;
 vm.createContext(c);vm.runInContext(block+'\nglobalThis.helpers={visionDailyPanel,visionCompareGroups,taskVisionRange,loadTaskVisionRecords};',c);
 return{...c.helpers,calls};
}

test('paused AI monitoring caps future daily fetches and before-after at its checkpoint',async()=>{
 const h=harness(),paused={...task,ai_review:{...task.ai_review,monitoring:{state:'awaiting_hq',reason:'reached_97',stopped_on:'2025-10-02'}}};
 assert.equal(h.taskVisionRange(paused).date_to,'2025-10-02');
 await h.loadTaskVisionRecords(paused);assert.equal(h.calls[0].filters.date_to,'2025-10-02');
 const items=[row('2025-10-01',.91),row('2025-10-02',.97),row('2025-10-03',.99)];
 const group=h.visionCompareGroups(items,'ceiling',paused)[0];assert.equal(group.after.day,'2025-10-02');
 const html=h.visionDailyPanel(items,'','ceiling',paused);
 assert.match(html,/data-ai-monitor-paused/);assert.match(html,/추가 자동 체크 중지/);assert.match(html,/본사 확인 대기/);
 assert.match(html,/97% 이상/);assert.doesNotMatch(html,/data-file="photo-2025-10-03"/);
});

test('stable checkpoint states three additional days and never turns the task into completed',()=>{
 const h=harness(),paused={...task,status:'observation_review_pending',ai_review:{...task.ai_review,monitoring:{state:'awaiting_hq',reason:'stable_90_3_days',stopped_on:'2025-10-03'}}};
 const html=h.visionDailyPanel([row('2025-10-03',.92)],'','ceiling',paused);
 assert.match(html,/추가 3일/);assert.match(html,/2%p 이내/);assert.match(html,/본사 확인 대기/);
 assert.equal(paused.status,'observation_review_pending');
});

test('active or already-confirmed monitoring does not replace the normal query end',()=>{
 const h=harness();
 for(const state of ['monitoring','not_required']){
  const active={...task,ai_review:{...task.ai_review,monitoring:{state,stopped_on:'2025-10-02'}}};
  assert.equal(h.taskVisionRange(active).date_to,'2025-10-03');
  assert.doesNotMatch(h.visionDailyPanel([row('2025-10-03',.98)],'','ceiling',active),/data-ai-monitor-paused/);
 }
});
test('before stays at task start across two weeks and future/pre-task photos are excluded',()=>{
 const h=harness(),items=[row('2025-09-29',.6),row('2025-10-01',.806444683,false),row('2025-10-02',.829255666,false),row('2025-10-03',.91278476),row('2025-10-06',.99)];
 const groups=h.visionCompareGroups(items,'ceiling',task);assert.equal(groups.length,1);assert.equal(groups[0].before.day,'2025-10-01');assert.equal(groups[0].after.day,'2025-10-03');assert.equal(groups[0].rows.length,3);
});
function reference(date,ratio,blocked=false,key='camera-main'){
 const d=row(date,ratio,false,key);d.comparison_only=true;d.pre_task_comparison=date<task.planned_start;
 d.quality_summary={surface_measurements:[{surface:'ceiling',installed_fraction:ratio,status:'estimated',held:blocked,reasons:blocked?['occluded']:[]}]};return d;
}
test('latest near-zero reference becomes the before across the Gantt start and only its later series is shown',()=>{
 const h=harness([],'2025-08-11'),items=[reference('2025-09-29',.0353433),reference('2025-09-30',.0239979),reference('2025-10-01',.8064447),reference('2025-10-02',.8292557),row('2025-10-03',.9127848)];
 const group=h.visionCompareGroups(items,'ceiling',task)[0];assert.equal(group.before.day,'2025-09-30');assert.equal(group.after.day,'2025-10-03');assert.equal(group.baselineFound,true);assert.equal(group.before.official,false);assert.deepEqual(Array.from(group.rows,r=>r.day),['2025-09-30','2025-10-01','2025-10-02','2025-10-03']);
 const html=h.visionDailyPanel(items,'','ceiling',task);assert.match(html,/data-file="photo-2025-09-30"/);assert.doesNotMatch(html,/2025-09-29/);assert.match(html,/2\.40%/);assert.match(html,/88\.88%p/);assert.match(html,/착수 전 비교용/);assert.match(html,/vision-trend/);assert.match(html,/data-date="2025-09-30" data-value="2\.40"/);assert.match(html,/data-date="2025-10-03" data-value="91\.28"/);
});
test('baseline range reaches the schedule origin independently of selected week and still permits earlier actual start',()=>{
 const h=harness([],'2025-08-11');assert.equal(h.taskVisionRange(task).date_from,'2025-08-11');assert.equal(h.taskVisionRange({...task,actual_start:'2025-08-01'}).date_from,'2025-08-01');
});
test('near-zero search picks the newest qualifying day instead of the global minimum or a previous installation cycle',()=>{
 const h=harness([],'2025-09-01'),group=h.visionCompareGroups([row('2025-09-28',0),row('2025-09-29',.9),row('2025-09-30',.03),row('2025-10-03',.95)],'ceiling',task)[0];assert.equal(group.before.day,'2025-09-30');assert.equal(group.rows.length,2);
});
test('blocked, rejected, missing-photo and expired low values cannot reset a verified baseline',()=>{
 const h=harness([],'2025-09-01');
 for(const broken of [reference('2025-10-02',.01,true),{...reference('2025-10-02',.01),review_state:'rejected'},{...reference('2025-10-02',.01),selected_photo_download_url:null},{...reference('2025-10-02',null),comparison_unavailable_reason:'retention_expired'}]){
  const group=h.visionCompareGroups([reference('2025-09-30',.024),row('2025-10-01',.8),broken,row('2025-10-03',.91)],'ceiling',task)[0];assert.equal(group.before.day,'2025-09-30');
 }
});
test('actual decreases remain in the series and missing calendar days do not become connecting trend segments',()=>{
 const h=harness([],'2025-09-01'),items=[reference('2025-09-30',.024),row('2025-10-01',.8),row('2025-10-02',.4),row('2025-10-03',.91)];const group=h.visionCompareGroups(items,'ceiling',task)[0];assert.equal(group.rows[2].value,.4);assert.equal(group.rows[2].delta,-40);
 const html=h.visionDailyPanel(items.filter(r=>r.observation_date!=='2025-10-02'),'','ceiling',task);assert.doesNotMatch(html,/data-from="2025-10-01" data-to="2025-10-03"/);assert.match(html,/data-from="2025-09-30" data-to="2025-10-01"/);
});
test('exact five percent qualifies and a slightly higher value does not',()=>{
 const h=harness([],'2025-09-01');assert.equal(h.visionCompareGroups([reference('2025-09-29',.05),reference('2025-09-30',.050001),row('2025-10-03',.91)],'ceiling',task)[0].before.day,'2025-09-29');
});
test('no near-zero baseline keeps first task observation and explains the unavailable construction-before reference',()=>{
 const h=harness([],'2025-09-01'),items=[reference('2025-09-30',.8),row('2025-10-01',.82),row('2025-10-03',.91)],group=h.visionCompareGroups(items,'ceiling',task)[0];assert.equal(group.before.day,'2025-10-01');assert.equal(group.baselineFound,false);assert.match(h.visionDailyPanel(items,'','ceiling',task),/5% 이하 비포 없음/);
});
test('an expired first task observation remains missing when no low baseline can be proved',()=>{
 const h=harness([],'2025-09-01'),first=reference('2025-10-01',null);delete first.selected_photo_download_url;first.comparison_unavailable_reason='retention_expired';const group=h.visionCompareGroups([first,row('2025-10-03',.91)],'ceiling',task)[0];assert.equal(group.before.day,'2025-10-01');assert.equal(group.baselineFound,false);
});
test('old camera contexts without any task-period observations cannot become the after',()=>{
 const h=harness([],'2025-09-01');for(const value of [.8,.03]){
  const groups=h.visionCompareGroups([reference('2025-09-29',value,false,'old-camera'),row('2025-10-03',.91,true,'current-camera')],'ceiling',task);assert.equal(groups.length,1);assert.equal(groups[0].key,'current-camera');
 }
 assert.match(h.visionDailyPanel([reference('2025-09-30',.024)],'','ceiling',task),/작업 시작 이후 등록된 사진이 없습니다/);
});
test('when latest observation is still at or below five percent it becomes the next baseline itself',()=>{
 const h=harness([],'2025-09-01'),groups=h.visionCompareGroups([reference('2025-09-30',0),row('2025-10-01',.8),row('2025-10-03',.02)],'ceiling',task);assert.equal(groups[0].before.day,'2025-10-03');assert.equal(groups[0].after.day,'2025-10-03');assert.equal(groups[0].rows.length,1);assert.equal(groups[0].baselineFound,true);
});
test('comparison renders only first/latest originals and their matching overlays',()=>{
 const h=harness(),html=h.visionDailyPanel([row('2025-10-01',.806444683,false),row('2025-10-02',.829255666,false),row('2025-10-03',.91278476)],'','ceiling',task);
 assert.equal((html.match(/<img /g)||[]).length,4);for(const id of ['photo-2025-10-01','photo-2025-10-03','overlay-2025-10-01','overlay-2025-10-03'])assert.match(html,new RegExp('data-file="'+id+'"'));
 assert.doesNotMatch(html,/data-file="photo-2025-10-02"|연결 작업 문맥/);assert.match(html,/91\.28%/);assert.match(html,/80\.64%/);assert.match(html,/82\.93%/);assert.match(html,/8\.35/);assert.match(html,/검토용/);assert.match(html,/vision-photo-times/);assert.match(html,/촬영 시각/);assert.match(html,/분석 시각/);
});
test('different camera/model contexts never share a before/after or daily delta',()=>{
 const h=harness(),groups=h.visionCompareGroups([row('2025-10-01',.7,true,'camera-a:model-a'),row('2025-10-03',.95,true,'camera-b:model-b')],'ceiling',task);
 assert.equal(groups.length,2);assert.ok(groups.every(g=>g.before.day===g.after.day));
});
test('same-day-only observation does not claim an unchanged prior day',()=>{
 const h=harness(),html=h.visionDailyPanel([row('2025-10-03',.95)],'','ceiling',task);assert.match(html,/같은 관측/);assert.doesNotMatch(html,/전일 대비\s*[+]?0\.00/);
});
test('missing overlay has an explicit placeholder and does not reuse original as overlay',()=>{
 const h=harness(),item=row('2025-10-03',.95);delete item.surface_measurements.ceiling.overlay_file_id;const html=h.visionDailyPanel([item],'','ceiling',task);assert.match(html,/오버레이 없음/);assert.equal((html.match(/data-file="photo-2025-10-03"/g)||[]).length,2);
});
test('rejected daily values remain excluded and have no repeat rejection control',()=>{
 const h=harness(),item={...row('2025-10-03',.95),review_state:'rejected'};const html=h.visionDailyPanel([item],'','ceiling',task);assert.match(html,/반려/);assert.doesNotMatch(html,/data-daily-reject=/);
});
test('task range is independent of selected week and includes actual start when present',()=>{
 const h=harness();assert.deepEqual(JSON.parse(JSON.stringify(h.taskVisionRange(task))),{date_from:'2025-10-01',date_to:'2025-10-03'});assert.equal(h.taskVisionRange({...task,actual_start:'2025-09-30'}).date_from,'2025-09-30');
});
test('full task loading splits 31-day windows and preserves scoped comparison option',async()=>{
 const h=harness();await h.loadTaskVisionRecords({...task,id:'task-2'}, {date_from:'2025-08-01',date_to:'2025-10-03'});assert.equal(h.calls.length,3);assert.deepEqual(h.calls.map(c=>[c.filters.date_from,c.filters.date_to]),[['2025-08-01','2025-08-31'],['2025-09-01','2025-10-01'],['2025-10-02','2025-10-03']]);assert.ok(h.calls.every(c=>c.code==='las-vegas'&&c.filters.task_id==='task-2'&&c.filters.schedule_id==='schedule-lv'&&c.filters.include_comparison===true));
});
test('an unavailable first image never silently shifts the before date',()=>{
 const h=harness(),before=row('2025-10-01',null,false);delete before.selected_photo_download_url;const groups=h.visionCompareGroups([before,row('2025-10-03',.91)],'ceiling',task);assert.equal(groups[0].before.day,'2025-10-01');assert.equal(groups[0].before.photoId,undefined);assert.match(h.visionDailyPanel([before,row('2025-10-03',.91)],'','ceiling',task),/원본 사진 없음/);
});
test('deadline-only review explains its reason even when analysis is missing',()=>{
 const h=harness(),html=h.visionDailyPanel([],'','ceiling',{...task,ai_review:{...task.ai_review,required:true,reasons:['finish_due']}});assert.match(html,/확인 필요/);assert.match(html,/계획 종료 하루 전/);
});
test('the AI queue thumbnail uses the current verified source photo and field evidence keeps precedence',()=>{
 const source=page.slice(page.indexOf('  function photoFor('),page.indexOf('  function ganttProgress('));const c={DailyPhoto:{forTask:()=>null},dailyItems:[],material:null,start:()=>'',finish:()=>''};vm.createContext(c);vm.runInContext(source,c);
 assert.equal(c.photoFor({ai_review:{source:{photo_file_id:'verified-camera-photo'}}}),'verified-camera-photo');assert.equal(c.photoFor({latest_submission:{files:[{id:'field-photo'}]},ai_review:{source:{photo_file_id:'verified-camera-photo'}}}),'field-photo');assert.equal(c.photoFor({ai_review:{source:null}}),undefined);
});
