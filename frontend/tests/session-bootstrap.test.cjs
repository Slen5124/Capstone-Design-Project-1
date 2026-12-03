const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const full=fs.readFileSync(process.env.ALOHA_CONNECTION_TEST_SOURCE||require('node:path').join(__dirname,'../src/aws-connection.js'),'utf8');
const start=full.indexOf('window.AWSConnection = {');
const source=full.slice(start,full.indexOf('\n};',start)+3);
const session={csrf:'test-session-csrf-123456789',role:'hq',site_code:'brea',schedule_id:'schedule',status:'approved',needs_relogin:false};
function setup(payload,{status=200}={}){
 let node=payload===undefined?null:{textContent:typeof payload==='string'?payload:JSON.stringify(payload),remove(){node=null}},calls=0;
 const context={window:{},URL,location:{origin:'https://portal.example.test'},Date:{now:()=>100000},document:{getElementById:id=>id==='aloha-session-bootstrap'?node:null},ProjectAPI:class{constructor(options){this.options=options}},fetch:async()=>{calls++;return {ok:status===200,json:async()=>session}}};
 vm.createContext(context);vm.runInContext(source,context);
 return {open:role=>context.window.AWSConnection.open(role),calls:()=>calls};
}
(async()=>{
 const valid=setup({issued_at:100000,session});const result=await valid.open('hq');
 assert.equal(valid.calls(),0,'a freshly authenticated HTML snapshot avoids /session');assert.equal(result.session.csrf,session.csrf);
 await valid.open('hq');assert.equal(valid.calls(),1,'bootstrap can be consumed only once per document');
 for(const payload of [undefined,'{broken',{issued_at:80000,session},{issued_at:110000,session},{issued_at:100000,session:{...session,role:'field'}},{issued_at:100000,session:{...session,status:'pending'}},{issued_at:100000,session:{...session,needs_relogin:true}},{issued_at:100000,session:{...session,csrf:''}}]){
  const fallback=setup(payload);await fallback.open('hq');assert.equal(fallback.calls(),1,'invalid, expired or mismatched snapshots use the server session endpoint');
 }
 const rejected=setup(undefined,{status:401});await assert.rejects(rejected.open('hq'));
 console.log('PASS: one-use authenticated HTML bootstrap, role/status/age validation, fallback and denied session');
})().catch(error=>{console.error(error);process.exitCode=1});
