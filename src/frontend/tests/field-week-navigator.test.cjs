const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const file=path.resolve(__dirname,'../dist/pages/field-api.js'),source=fs.readFileSync(file,'utf8'),start=source.indexOf('const FieldAPI ='),scope={module:{exports:{}},require:require('node:module').createRequire(file)};
vm.runInNewContext(source.slice(start,source.indexOf('\n(() => {',start)),scope);const F=scope.module.exports;
const home={period_start:'2025-09-29',period_finish:'2025-10-05',timezone:'America/Los_Angeles'};
const summary=require('../src/task-summary.js');
const progress=summary.currentProgress([{planned_finish:'2025-11-24',latest_submission:{details:{is_demo:true}}}],'2025-08-11',home.timezone,'2026-12-09');
test('lookup labels use the loaded period',()=>{
 const v=F.weekView(home,'2025-08-11',progress,'ko-KR');
 assert.equal(v.week,8);assert.equal(v.weekLabel,'8주차');assert.equal(v.todoLabel,'8주차 할 일');assert.equal(v.range,'09.29 — 10.05');
});
test('header keeps the HQ reference week and date while lookup week changes',()=>{
 const selected={...home,period_start:'2025-09-15',period_finish:'2025-09-21'};
 const v=F.weekView(selected,'2025-08-11',progress,'ko-KR');
 assert.equal(v.weekLabel,'6주차');assert.equal(v.todoLabel,'6주차 할 일');
 assert.equal(v.referenceWeekLabel,'8주차');assert.equal(v.referenceRange,'09.29 — 10.05');
 assert.equal(v.referenceCaption,'진행 기준');assert.match(v.referenceDateLabel,/2025\.10\.03/);assert.equal(v.todayWeekLabel,undefined);
 const en=F.weekView(selected,'2025-08-11',progress,'en-US');
 assert.equal(en.referenceWeekLabel,'Week 8');assert.equal(en.todoLabel,'Week 6 tasks');assert.equal(en.referenceCaption,'Progress as of');
});
test('live HQ basis and absent current week never fall back to the lookup week',()=>{
 const live=summary.currentProgress([{planned_finish:'2025-11-24'}],'2025-08-11',home.timezone,'2025-10-06');
 const v=F.weekView(home,'2025-08-11',live,'en-US');assert.equal(v.referenceWeekLabel,'Week 9');assert.match(v.referenceDateLabel,/2025\.10\.06/);
 const unknown=F.weekView(home,'2025-08-11',null,'ko');assert.equal(unknown.referenceWeekLabel,'—');assert.equal(unknown.referenceDateLabel,'—');
 const ended=F.weekView(home,'2025-08-11',{date:'2025-10-03',week:null,basis:'demo'},'ko');assert.equal(ended.referenceWeekLabel,'—');assert.equal(ended.referenceRange,'');
});
test('arrow selection stops at the offered boundaries without inventing another week',()=>{
 const choices=F.weekChoices('2025-08-11',[{finish:'2025-11-24'}],8);
 assert.equal(F.adjacentWeek(choices,choices[0].start,-1),null);
 assert.equal(F.adjacentWeek(choices,choices.at(-1).start,1),null);
 assert.equal(F.adjacentWeek(choices,choices[7].start,1),choices[8].start);
 assert.equal(F.adjacentWeek(choices,choices[7].start,-1),choices[6].start);
 assert.equal(F.adjacentWeek(choices,'not-a-week',1),null);
});
test('the touch picker retains a single native select and accessible previous/next controls',()=>{
 const html=F.contextControls(true);
 assert.equal((html.match(/id="api-week"/g)||[]).length,1);assert.match(html,/api-week-prev/);assert.match(html,/api-week-next/);
 assert.match(html,/field-week-picker/);assert.match(html,/data-no-translate/);
});
