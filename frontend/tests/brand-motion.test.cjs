const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(process.env.ALOHA_BRAND_TEST_SOURCE||path.join(__dirname,'../src/brand-motion.js'),'utf8');
function run({stamp,pathname='/fe/index.html',reduced=false,blocked=false,error=false,ready=false,photosReady=false}={}){
  const store=new Map(stamp===undefined?[]:[['aloha-entry-motion-v1',String(stamp)]]),events={},timers=new Map();
  let overlay=null,observer,listener,connected=false,now=100000;
  const form={addEventListener:(name,fn)=>listener=fn};
  const body={dataset:{ready:String(ready),entryReady:String(photosReady)},append:el=>{overlay=el;connected=true},hasAttribute:()=>error};
  const document={readyState:'complete',body,querySelectorAll:()=>[],querySelector:()=>form,
    createElement:()=>({setAttribute(){},remove(){connected=false}}),
    addEventListener:(name,fn)=>events[name]=fn,removeEventListener:name=>delete events[name]};
  const media={matches:reduced,addEventListener:(name,fn)=>events.media=fn,removeEventListener:()=>delete events.media};
  const context={document,location:{pathname},sessionStorage:{getItem:key=>{if(blocked)throw Error('blocked');return store.get(key)},removeItem:key=>store.delete(key),setItem:(key,value)=>store.set(key,value)},
    window:{matchMedia:()=>media,addEventListener:(name,fn)=>events[name]=fn,removeEventListener:name=>delete events[name]},Date:{now:()=>now},
    setTimeout:(fn,ms)=>{timers.set(fn,ms);return fn},clearTimeout:fn=>timers.delete(fn),
    MutationObserver:class{constructor(fn){observer=fn}observe(){}disconnect(){observer=null}}};
  vm.runInNewContext(source,context);
  return {store,events,timers,get overlay(){return overlay},get connected(){return connected},submit:()=>listener?.({defaultPrevented:false}),fail:()=>{error=true;observer?.()},ready:()=>{body.dataset.ready='true';observer?.()},photosReady:()=>{body.dataset.entryReady='true';observer?.()}};
}
for(const stamp of [undefined,1,'bad',110000])assert.equal(run({stamp}).connected,false,'missing, expired, invalid or future marker must not animate');
assert.equal(run({stamp:99999,reduced:true}).connected,false);
assert.equal(run({stamp:99999,blocked:true}).connected,false);
let app=run({stamp:99999});assert.ok(app.connected);assert.equal(app.store.size,0,'consume exactly once');assert.ok(app.overlay.innerHTML.includes('ALOHA'));assert.deepEqual([...app.timers.values()],[1650]);
[...app.timers.keys()][0]();assert.equal(app.connected,false);assert.equal(app.timers.size,0);
app=run({stamp:99999});app.fail();assert.equal(app.connected,false,'reveal boot errors immediately');assert.equal(app.timers.size,0);
app=run({stamp:99999,error:true});assert.equal(app.connected,false);
app=run({stamp:99999});app.events.keydown({key:'Escape'});assert.equal(app.connected,false);
app=run({stamp:99999});app.events.keydown({key:'Tab'});assert.equal(app.connected,false);
app=run({stamp:99999});app.events.pointerdown();assert.equal(app.connected,false);
app=run({stamp:99999});app.events.focusin();assert.equal(app.connected,false);
app=run({stamp:99999});app.events.media({matches:true});assert.equal(app.connected,false);
app=run({stamp:99999});app.events.pagehide();assert.equal(app.connected,false);
const login=run({pathname:'/login',stamp:99999});assert.equal(login.store.size,0,'failed login clears marker');login.submit();assert.equal(login.store.get('aloha-entry-motion-v1'),'100000');
assert.equal(run({pathname:'/signup',stamp:99999}).connected,false);
assert.equal(run({pathname:'/account-status',stamp:99999}).connected,false);
assert.equal(run({pathname:'/fe/02-field-submission.html',stamp:99999,ready:true,photosReady:true}).connected,false,'ready field screen and previews skip remaining motion');
app=run({pathname:'/fe/02-field-submission.html',stamp:99999});app.ready();assert.ok(app.connected,'field preview preparation may continue within the bounded effect');app.photosReady();assert.equal(app.connected,false);assert.equal(app.timers.size,0);
app=run({pathname:'/fe/aws-02-field-submission.html',stamp:99999,photosReady:true});assert.ok(app.connected);app.ready();assert.equal(app.connected,false);
app=run({pathname:'/fe/index.html',stamp:99999,ready:true,photosReady:true});assert.ok(app.connected,'HQ entry timing remains unchanged');
app=run({pathname:'/fe/02-field-submission.html',stamp:99999,ready:true});[...app.timers.keys()][0]();assert.equal(app.connected,false,'slow previews cannot extend the 1650ms limit');
const css=fs.readFileSync(path.join(__dirname,'../src/brand-motion.css'),'utf8');assert.ok(css.includes('prefers-reduced-motion:reduce'));assert.ok(css.includes('pointer-events:none'));
for(const file of ['aws-index.html','aws-02-field-submission.html'])assert.ok(fs.readFileSync(path.join(__dirname,'../dist',file),'utf8').includes('src="brand-motion.js?v='));
console.log('PASS: bounded one-use motion, errors, reduced motion, navigation, blocked storage and production injection');
