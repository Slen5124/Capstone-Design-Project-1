const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../src/pages/aws-native.js'), 'utf8');
const initialLoad = source.slice(source.indexOf('async function load(){'), source.indexOf('function changeWeek'));

assert.match(initialLoad, /page==='report'\?api\.reportInput\(/, 'only the report page may load report input during initial render');
assert.equal((initialLoad.match(/api\.reportInput\(/g) || []).length, 1);
assert.match(source, /!compact&&t\.processing_route==='ai'/, 'AI task details may lazy-load report input');
assert.match(source, /material\?\.tasks\?\./, 'review cards must remain usable before lazy material arrives');
assert.match(source, /DailyPhoto\?\.forTask\(/, 'task photos keep scoped routing while home is map-only');
assert.match(source, /DailyPhoto\.homeLabel\(latest\)/, 'home photo status labels come from the shared routing rules');
assert.match(initialLoad, /\['home','gantt','review'\]\.includes\(page\)\?api\.dailyRecords\(/, 'non-report pages use a light current-week photo projection');
const builtNative = fs.readFileSync(path.join(__dirname, '../dist/pages/aws-native.js'), 'utf8');
assert(builtNative.indexOf('Small, side-effect-free photo routing helpers') < builtNative.indexOf('Live data bindings'), 'photo router must be defined before the page runtime');
console.log('PASS: report input is report-page initial or AI-detail lazy only; home/gantt/review avoid the heavy request');

const vm=require('node:vm');
const createStart=source.indexOf('  async function createReport(mode){');
const createSource=require('./function-source.cjs')(source,'async function createReport(mode){');
(async()=>{
  let polls=0,loaded=0,created,now=0;
  const nodes=new Map();
  const context={creating:false,material:{ready_for_final:false},site:{code:'las-vegas',role:'hq'},activeSchedule:'vegas-schedule',
    start:()=> '2025-09-15',crypto:{randomUUID:()=> 'request-id'},Date:{now:()=>now},setTimeout:fn=>{now+=3000;fn()},
    $:id=>{if(!nodes.has(id))nodes.set(id,{});return nodes.get(id)},error:e=>{throw e},
    api:{invalidate:()=>{},createReport:async(...args)=>{created=args;return {id:'job'}},reports:async(code,schedule)=>{
      assert.equal(code,'las-vegas');assert.equal(schedule,'vegas-schedule');polls++;return {items:[{id:'job',status:polls===1?'pending':'validated',report_file_id:polls===1?null:'pdf'}]}}},
    load:async()=>{assert.equal(polls,2,'reload must wait for the worker PDF');loaded++}};
  vm.createContext(context);vm.runInContext(createSource,context);await context.createReport('draft');
  assert.equal(created[0],'las-vegas');assert.equal(created[1],'vegas-schedule');assert.equal(created[2].week_start,'2025-09-15');
  assert.equal(loaded,1);assert.equal(context.creating,false);
  console.log('PASS: report generation polls the selected site job until its PDF is registered');
})().catch(e=>{console.error(e);process.exitCode=1});
