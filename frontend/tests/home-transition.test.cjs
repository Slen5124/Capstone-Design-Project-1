const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../src/pages/aws-native.js'),'utf8');
const functions=source.slice(source.indexOf('  function readStore('),source.indexOf('  function renderOtherStore('));
(async()=>{
 const pending={},calls=[],frames=[];
 const context={Map,Date,Promise,api:{},storeViews:new Map(),storeGeneration:0,chosenSite:'brea',week:6,loadedWeek:6,site:{code:'brea'},session:{site_code:'brea'},sites:[],
  catalogue:()=>[{id:'brea'},{id:'costa-mesa'},{id:'las-vegas'}],AWSStoreChat:{resolve:({id,week})=>{calls.push([id,week]);return new Promise(resolve=>pending[id]=resolve)}},
  $:()=>({setAttribute(){}}),document:{querySelectorAll:()=>[]},resetPhotos(){},history:{replaceState(){}},link:()=>'',navigation(){},renderHome(){frames.push(context.chosenSite)},chatChanged(){},error:e=>{throw e}};
 vm.createContext(context);vm.runInContext(functions,context);
 const costa=context.selectSite('costa-mesa');assert.equal(context.chosenSite,'brea');assert.equal(frames.length,0,'pending data cannot repaint an empty store');
 const vegas=context.selectSite('las-vegas');pending['las-vegas']({ready:true,connected:true});await vegas;
 assert.equal(context.chosenSite,'las-vegas');assert.deepEqual(frames,['las-vegas']);
 pending['costa-mesa']({ready:true,connected:true});await costa;assert.equal(context.chosenSite,'las-vegas','late responses cannot replace the current selection');
 await context.selectSite('costa-mesa');assert.equal(calls.length,2,'resolved store views are reused');
 await context.selectSite('brea');assert.equal(context.chosenSite,'brea');assert.equal(calls.length,2);
 console.log('PASS: store selection commits once after data, ignores stale responses and reuses scoped views');
})().catch(e=>{console.error(e);process.exitCode=1});
