const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const listeners={},frame={dataset:{},setAttribute(k,v){this[k]=v},querySelector:()=>null};
class Image{constructor(){this.nodeType=1;this.dataset={};this.hidden=false;this.complete=false;this.naturalWidth=0;this.src='';this.classList={remove(){},add(){}}}getAttribute(k){return k==='src'?this.src:null}matches(){return true}closest(){return frame}}
const img=new Image();let mutations;
const context={HTMLImageElement:Image,window:{},document:{body:{},querySelectorAll:()=>[img],addEventListener:(type,fn)=>listeners[type]=fn},MutationObserver:class{constructor(fn){mutations=fn}observe(){}}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/media-state.js'),'utf8'),context);
assert.equal(img.dataset.mediaState,'loading','photos start concealed until loaded');assert.equal(frame['aria-busy'],'true');
img.src='blob:first';mutations([{type:'attributes',target:img}]);assert.equal(img.dataset.mediaState,'loading');
img.complete=true;img.naturalWidth=640;listeners.load({target:img});assert.equal(img.dataset.mediaState,'ready');assert.equal(frame['aria-busy'],'false');
img.src='blob:next';img.complete=false;img.naturalWidth=0;mutations([{type:'attributes',target:img}]);assert.equal(img.dataset.mediaState,'loading','changing src conceals the reused photo again');
img.hidden=true;listeners.error({target:img});assert.equal(img.dataset.mediaState,'error','failed hidden originals still finish their loading state');assert.equal(frame['aria-busy'],'false');
img.hidden=false;img.src='';listeners.error({target:img});assert.equal(img.dataset.mediaState,'error','API failure before a URL exists must also remain concealed');
console.log('PASS: pending, successful, reused and failed photos share concealed-until-ready state');
