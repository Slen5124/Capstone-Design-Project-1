const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../dist/pages/aws-native.js'),'utf8');
const line=source.match(/^    const displayed=entries.map.*$/m)[0];
function run(entry,c){const ctx={entries:[entry],chosenSite:'las-vegas',connected:!!c.connected,c,AlohaTaskSummary:require('../src/task-summary.js')};vm.runInNewContext(line+';globalThis.result=displayed',ctx);return ctx.result[0]}
const current={id:'las-vegas',count:4,actionsKnown:true};
assert.equal(run(current,{ready:false}).count,4,'loading selected site cannot erase authoritative four pending tasks');
assert.equal(run(current,{ready:true,connected:false}).count,4,'a detail error cannot erase its known pending badge');
assert.equal(run(current,{ready:true,connected:true,all:[],requests:[]}).count,4,'detail/weekly data cannot replace the same global count used in the sidebar');
assert.equal(run({...current,count:0},{connected:true,all:[{id:'old',status:'review_pending'}]}).count,0,'authoritative zero clears a stale badge');
assert.equal(run({id:'las-vegas',actionsKnown:false},{connected:true,all:[{id:'a',status:'review_pending'},{id:'b',status:'confirmed'}],requests:[]}).count,1);
console.log('PASS: the selected map badge preserves authoritative counts through loading/error/detail changes');
