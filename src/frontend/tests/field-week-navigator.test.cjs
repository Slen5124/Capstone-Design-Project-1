const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const file=path.resolve(__dirname,'../dist/pages/field-api.js'),source=fs.readFileSync(file,'utf8'),start=source.indexOf('const FieldAPI ='),scope={module:{exports:{}},require:require('node:module').createRequire(file)};
vm.runInNewContext(source.slice(start,source.indexOf('\n(() => {',start)),scope);const F=scope.module.exports;
const home={period_start:'2025-09-29',period_finish:'2025-10-05',timezone:'America/Los_Angeles'};
test('selected week labels derive from the loaded period and share the schedule origin',()=>{
 const v=F.weekView(home,'2025-08-11',new Date('2026-12-08T13:00:00Z'),'ko-KR');
 assert.equal(v.week,8);assert.equal(v.weekLabel,'8주차');assert.equal(v.todoLabel,'8주차 할 일');
 assert.equal(v.range,'09.29 — 10.05');assert.equal(v.todayWeek,70);assert.match(v.todayWeekLabel,/70주차/);
});
test('today uses site midnight and DST rather than the browser or selected demo week',()=>{
 const a=F.weekView(home,'2025-08-11',new Date('2025-10-06T06:59:00Z'),'en-US');
 const b=F.weekView(home,'2025-08-11',new Date('2025-10-06T07:01:00Z'),'en-US');
 assert.equal(a.todayWeek,8);assert.equal(b.todayWeek,9);assert.equal(a.week,8);assert.equal(b.week,8);
 assert.match(b.todoLabel,/Week 8/);assert.match(b.todayWeekLabel,/9/);
 const before=F.weekView(home,'2025-08-11',new Date('2025-08-10T12:00:00Z'),'en-US');assert.equal(before.todayWeekLabel,'Before schedule start');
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
