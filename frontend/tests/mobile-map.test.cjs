const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/aws-map.js'),'utf8');
const move=source.slice(source.indexOf('function moveCamera('),source.indexOf('function point('));
const ctx={render(){},camera:null};vm.createContext(ctx);vm.runInContext(move+';moveCamera(-120,-40,1000)',ctx);
assert.equal(ctx.camera[0],-120,'whole-world view must move on first drag without requiring zoom');
assert.equal(ctx.camera[1],-40);
vm.runInContext('moveCamera(-9999,9999,1000)',ctx);assert.equal(ctx.camera[0],-500);assert.equal(ctx.camera[1],250);
const layout=source.slice(source.indexOf('function layout('),source.indexOf('function setupControls('));
const c={point:()=>({x:180,y:200})};vm.createContext(c);vm.runInContext(layout+';this.layout=layout',c);
const items=['브레아','라스베이거스','코스타메사','볼더','벌링게임','미시간 애비뉴','피츠버그','토런스','베니스'].map((name,id)=>({name,id,count:id<2?2:0}));
const boxes=c.layout(items,{left:0,top:-213,right:1000,bottom:713},2.8);
assert.equal(boxes.length,9);
for(const b of boxes){assert.ok(b.width/2.8>=110);assert.equal(b.height/2.8,32);assert.ok(b.left>=0&&b.left+b.width<=1000)}
for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){const a=boxes[i],b=boxes[j];assert.ok(!(a.left<b.left+b.width&&b.left<a.left+a.width&&a.top<b.top+b.height&&b.top<a.top+a.height),'touch-sized site labels must not overlap')}
assert.ok(!source.includes('setTimeout(()=>{suppressUntil=0},0)'),'drag must not clear click suppression before compatibility click');
const listeners=new Map();let released=0;
const svg={addEventListener:(type,handler)=>listeners.set(type,handler)};
const releaseWiring=source.split('\n').find(line=>line.includes("svg.addEventListener('pointerup',release)"));
vm.runInNewContext(releaseWiring,{svg,release:()=>released++});
listeners.get('lostpointercapture')({target:{tagName:'path'}});
assert.equal(released,0,'implicit child-to-SVG capture transfer must not end a touch drag');
listeners.get('lostpointercapture')({target:svg});assert.equal(released,1,'losing SVG capture still releases the pointer');
listeners.get('pointercancel')({target:svg});assert.equal(released,2,'browser cancellation still releases the pointer');
console.log('PASS: world pan bounds, readable mobile labels, non-overlapping 9-store layout and drag click suppression');
