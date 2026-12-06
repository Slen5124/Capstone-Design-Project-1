const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../src/aws-site-create.js'),'utf8');
function fixture(){
 const controls={},listeners={},calls=[],pending=[],saved=[];let html='';
 for(const key of ['name','country','city','latitude','longitude','timezone','schedule_pdf','code','camera_url'])controls[key]={value:'',files:[],readOnly:false,validity:{valid:true},addEventListener(event,fn){listeners[key+event]=fn},setCustomValidity(message){this.message=message},focus(){},reportValidity(){return !this.message}};
 const nodes={'.form-error':{},'[type=submit]':{},'[data-zone-hint]':{},'.store-location-status':{},'[data-zone-mode]':{},'[data-cancel]':{}};
 const form={elements:controls,querySelector:key=>nodes[key],querySelectorAll:()=>Object.values(controls)};
 const context={window:{DemoUI:{dialog:(title,body)=>{html=body;return{el:{querySelector:()=>form},close(){}}},toast(){}}},crypto:{randomUUID:()=> 'test-id'},Intl,URLSearchParams,FormData:class{*[Symbol.iterator](){for(const [key,field] of Object.entries(controls))yield[key,field.value]}},document:{querySelector:()=>null},setTimeout:()=>1,clearTimeout(){},console};
 vm.runInNewContext(source,context);
 context.window.AWSSiteCreate({api:{siteTimezone:(lat,lon)=>{calls.push([lat,lon]);return new Promise((resolve,reject)=>pending.push({resolve,reject}))},createSite:async body=>{saved.push(body);return{code:'test'}}},onCreated:async()=>{}});
 const input=(key,value)=>{controls[key].value=value;listeners[key+'input']?.({target:controls[key]})};
 return{controls,nodes,calls,pending,saved,input,form,get html(){return html}};
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 const search=fixture();assert.match(search.html,/list="store-timezone-options-/,'timezone search is visible immediately');assert.match(search.html,/Asia\/Seoul/);assert.match(search.html,/서울/);
 assert.equal(search.controls.timezone.readOnly,false);
 search.input('timezone','London');listenersChange(search);assert.equal(search.controls.timezone.value,'Europe/London');assert.equal(search.calls.length,0);
 search.input('timezone','Las Vegas');listenersChange(search);assert.equal(search.controls.timezone.value,'America/Los_Angeles');
 search.input('timezone','서울');listenersChange(search);assert.equal(search.controls.timezone.value,'Asia/Seoul');
 search.input('timezone','not-a-zone');await search.form.onsubmit({preventDefault(){}});assert.equal(search.saved.length,0);assert.match(search.nodes['.form-error'].textContent,/시간대/);
 search.input('timezone','+09:00');await search.form.onsubmit({preventDefault(){}});assert.equal(search.saved.length,0,'fixed offsets are not submitted as IANA zones');
 const auto=fixture();auto.input('latitude','37.56');auto.input('longitude','126.97');const first=auto.form.onsubmit({preventDefault(){}});await tick();auto.pending[0].resolve({timezone:'Asia/Seoul'});await first;assert.equal(auto.saved[0].timezone,'Asia/Seoul');
 const race=fixture();race.controls.timezone.value='Asia/Seoul';race.input('latitude','51.5');race.input('longitude','-0.12');assert.equal(race.controls.timezone.value,'','coordinate change clears the old automatic timezone before debounce');const submit=race.form.onsubmit({preventDefault(){}});await tick();assert.deepEqual(race.calls,[[51.5,-0.12]]);race.pending[0].resolve({timezone:'Europe/London'});await submit;assert.equal(race.saved[0].timezone,'Europe/London');
 const stale=fixture();stale.input('latitude','37.56');stale.input('longitude','126.97');const old=stale.form.onsubmit({preventDefault(){}});await tick();stale.input('longitude','');stale.pending[0].resolve({timezone:'Asia/Seoul'});await old;assert.equal(stale.controls.timezone.value,'');assert.equal(stale.saved.length,0);
 const manual=fixture();manual.input('latitude','37.56');manual.input('longitude','126.97');const inFlight=manual.form.onsubmit({preventDefault(){}});await tick();manual.input('timezone','Europe/London');assert.equal(manual.nodes['[type=submit]'].disabled,true);await manual.form.onsubmit({preventDefault(){}});manual.pending[0].resolve({timezone:'Asia/Seoul'});await inFlight;assert.equal(manual.controls.timezone.value,'Europe/London');assert.equal(manual.saved[0].timezone,'Europe/London');assert.equal(manual.saved.length,1,'direct input during lookup cannot duplicate submission');
 console.log('PASS: visible city/IANA search, invalid selection, fresh automatic submission, empty-coordinate/stale response protection, manual choice during lookup');
 function listenersChange(f){f.controls.timezone.onchange?.();}
})().catch(error=>{console.error(error);process.exitCode=1});
