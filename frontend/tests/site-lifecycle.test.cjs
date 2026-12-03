const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const moduleApi=require('../src/site-lifecycle.js');
test('sidebar separates closed sites and treats legacy rows as active',()=>{
  assert.equal(typeof moduleApi.groupSites,'function');
  assert.deepEqual(moduleApi.groupSites([{code:'a'},{code:'b',lifecycle_status:'closed'},{code:'c',lifecycle_status:'active'}]),{
    active:[{code:'a'},{code:'c',lifecycle_status:'active'}],closed:[{code:'b',lifecycle_status:'closed'}]});
});
test('all conditions and uncompleted work remain visible in confirmation',()=>{
  assert.equal(typeof moduleApi.summaryText,'function');
  const text=moduleApi.summaryText({period_ended:true,all_tasks_confirmed:false,unfinished_tasks:7,total_tasks:9,pending_change_requests:2,planned_finish:'2025-10-01',local_today:'2026-12-03'});
  assert.match(text,/7/);assert.match(text,/2/);assert.match(text,/2025-10-01/);assert.match(text,/기간/);
});
