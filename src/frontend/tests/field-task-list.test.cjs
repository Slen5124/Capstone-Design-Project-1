const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.resolve(__dirname,'../dist/pages/field-api.js'),'utf8'),start=source.indexOf('const FieldAPI ='),scope={module:{exports:{}},require:require('node:module').createRequire(path.resolve(__dirname,'../dist/pages/field-api.js'))};
vm.runInNewContext(source.slice(start,source.indexOf('\n(() => {',start)),scope);const F=scope.module.exports;

// Behavior table captured before refactoring; statuses come from the API contract.
const states=[
 ['planned',true,2],['ai_observing',false,2],['field_confirmation_required',true,0],
 ['rejected',true,0],['confirmed',false,4],['accepted',false,1],['review_pending',false,1],
 ['completion_requested',false,1],['observation_review_pending',false,2],['ai_observation_accepted',false,2],['unknown',false,2]
];
test('task filters, counts and priority preserve the status/handoff/history/photo matrix',()=>{
 assert.equal(typeof F.taskList,'function');assert.equal(typeof F.taskPriority,'function');
 for(const [status,action,priority] of states)for(const handoff of [false,true])for(const history of [false,true])for(const submitted of [false,true])for(const missingPhoto of [false,true]){
  const task={id:'task',status,handoffs:handoff?[{}]:[],field_history_only:history,latest_submission:submitted?{id:'proof'}:null};
  const rows=[task],needed=new Set(missingPhoto?['task']:[]),before=JSON.stringify(rows);
  const expected={all:!history,action:missingPhoto||handoff||action,submitted:status!=='rejected'&&(submitted||status==='confirmed')};
  for(const filter of ['all','action','submitted','other','',null,undefined]){
   const visible=F.taskList(rows,filter,needed),want=expected[filter]??expected.submitted;
   assert.equal(visible.length,Number(want),JSON.stringify({status,handoff,history,submitted,missingPhoto,filter}));
   if(want)assert.equal(visible[0],task);
  }
  assert.equal(F.taskPriority(task),handoff?0:priority);
  assert.equal(F.fieldWork({tasks:[task],counts:{}},rows).counts.needs_field_action,Number(handoff||action));
  assert.equal(JSON.stringify(rows),before);
 }
});

test('filtering preserves incoming order and unknown filters keep the submitted-history behavior',()=>{
 const rows=[{id:'done',status:'confirmed',field_history_only:true},{id:'plan',status:'planned'},{id:'sent',status:'review_pending',latest_submission:{id:'proof'}}];
 assert.deepEqual(Array.from(F.taskList(rows,'all'),t=>t.id),['plan','sent']);
 assert.deepEqual(Array.from(F.taskList(rows,'submitted'),t=>t.id),['done','sent']);
 assert.deepEqual(Array.from(F.taskList(rows,'not-a-filter'),t=>t.id),['done','sent']);
 assert.deepEqual(Array.from(F.taskList([], 'action')),[]);
 assert.equal(rows.length,3);
});
