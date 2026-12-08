const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../dist/aws-map.js'),'utf8');
const frames=source.slice(source.indexOf('function renderRows('),source.indexOf('motionPreference.addEventListener'));
const helperStart=source.indexOf('function crossesBox('),helpers=helperStart<0?'':source.slice(helperStart,source.indexOf('function setupControls('));
function element(){return {attributes:{},setAttribute(k,v){this.attributes[k]=String(v)},getAttribute(k){return this.attributes[k]}}}
function row(x,y,left,top,width=100,height=32){return {p:{x,y,left,top,width,height,unit:1},offset:{x:left-x,y:top-y},from:{x:left-x,y:top-y},goal:{x:left-x,y:top-y},label:element(),line:element(),started:0}}
const rows=[row(10,100,400,90),row(250,40,220,80,110,50)];
const c={motionPreference:{matches:true},document:{hidden:false},markerRows:new Map(rows.map((r,i)=>[i,r])),attribute:(el,key,value)=>el.setAttribute(key,value)};
vm.createContext(c);vm.runInContext(helpers+frames+';renderRows(200)',c);
function points(d){const n=(d.match(/-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi)||[]).map(Number);return Array.from({length:n.length/2},(_,i)=>({x:n[i*2],y:n[i*2+1]}))}
function hits(path,box){for(let i=1;i<path.length;i++)for(let j=1;j<500;j++){const t=j/500,x=path[i-1].x+(path[i].x-path[i-1].x)*t,y=path[i-1].y+(path[i].y-path[i-1].y)*t;if(x>box.left&&x<box.left+box.width&&y>box.top&&y<box.top+box.height)return true}return false}
const routed=points(rows[0].line.getAttribute('d'));assert.ok(routed.length>=2,'each visible pin retains its connection');assert.equal(hits(routed,rows[1].p),false,'a leader must go around another site label');
assert.deepEqual(routed[0],{x:10,y:100});assert.ok(routed.at(-1).x===400||routed.at(-1).y===90||routed.at(-1).y===122);
// Animation frames must route around the actual interpolated boxes, not their future target.
for(const elapsed of [0,45,90,135,180]){
 const a=row(10,100,400,90),b=row(250,40,220,180,110,50);b.from={x:-30,y:40};b.goal={x:-30,y:140};
 const ctx={...c,markerRows:new Map([[0,a],[1,b]]),motionPreference:{matches:false},easeOffset:(from,to,ms)=>({x:from.x+(to.x-from.x)*ms/180,y:from.y+(to.y-from.y)*ms/180,done:ms>=180})};
 vm.createContext(ctx);vm.runInContext(helpers+frames+`;renderRows(${elapsed})`,ctx);
 const box={left:b.p.x+b.offset.x,top:b.p.y+b.offset.y,width:b.p.width,height:b.p.height};
 assert.equal(hits(points(a.line.getAttribute('d')),box),false,'moving labels must not temporarily cover another leader');
}
const layout=source.slice(source.indexOf('function layout('),source.indexOf('function crossesBox(')>0?source.indexOf('function crossesBox('):source.indexOf('function setupControls('));
const l={point:s=>s.pin};vm.createContext(l);vm.runInContext(layout+';this.layout=layout',l);
const placed=l.layout([{id:'a',name:'A',pin:{x:180,y:200}},{id:'b',name:'B',pin:{x:420,y:270}}],{left:0,top:0,right:1000,bottom:500},1,new Map([['a',{x:180,y:200,left:400,top:250,unit:1}]]));
assert.equal(420>placed[0].left&&420<placed[0].left+placed[0].width&&270>placed[0].top&&270<placed[0].top+placed[0].height,false,'a cached label cannot cover another site pin');
console.log('PASS: leader paths avoid labels at rest and during motion; cached labels leave pins visible');
