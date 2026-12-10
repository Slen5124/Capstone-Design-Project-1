const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../dist/pages/aws-native.js'),'utf8');
const context={reviewRange:'current',week:8,activeOrigin:'2025-08-11',day:86400000,date:'2025-10-05',ganttProgress:()=>({date:context.date}),iso:n=>new Date(n).toISOString().slice(0,10),start:()=> '2025-09-22',finish:()=> '2025-09-28'};
vm.createContext(context);vm.runInContext(source.slice(source.indexOf('  function reviewPeriod('),source.indexOf('  function syncReviewURL(')),context);
assert.equal(context.reviewPeriod().start,'2025-09-29');assert.equal(context.reviewPeriod().end,'2025-10-05');assert.equal(context.reviewPeriod().week,8);
context.date='2025-10-06';assert.equal(context.reviewPeriod().start,'2025-10-06');assert.equal(context.reviewPeriod().week,9);
context.date='2025-11-02';assert.equal(context.reviewPeriod().start,'2025-10-27','DST dates still use the site calendar Monday');
context.date=null;assert.equal(context.reviewPeriod().start,null);
context.reviewRange='custom';assert.equal(context.reviewPeriod().start,'2025-09-22');assert.equal(context.reviewPeriod().end,'2025-09-28');
const initial=source.match(/^  let reviewRange=.*$/m)[0];
for(const [query,scope,expected] of [['?range=current','pending','current'],['?range=week','completed','custom'],['?range=custom','pending','custom'],['?scope=week','week','custom'],['?range=all','completed','all']]){
 const c={params:new URLSearchParams(query),scope};vm.createContext(c);vm.runInContext(initial+'\nglobalThis.result=reviewRange',c);assert.equal(c.result,expected);
}
const i18n=require(process.argv[3]?path.resolve(process.argv[3]):'../src/i18n.js');
assert.equal(i18n.translate('반려 대기 1'),'Awaiting resubmission 1');assert.equal(i18n.translate('주차 지정'),'Choose week');
console.log('PASS: current/custom calendar weeks, DST boundaries, legacy URL mapping and review labels');
