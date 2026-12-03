const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.resolve(__dirname,'..'),read=n=>fs.readFileSync(path.join(root,'src',n),'utf8');
function element(tag){
 const node={tag,attrs:{},dataset:{},style:{},children:[],textContent:'',getAttribute(k){return this.attrs[k]??null},setAttribute(k,v){this.attrs[k]=String(v)},getScreenCTM(){return null},append(child){child.parentNode=this;this.children.push(child)},remove(){this.parentNode.children=this.parentNode.children.filter(c=>c!==this);this.parentNode=null},querySelector(selector){const visit=n=>n.children.flatMap(c=>[c,...visit(c)]);return visit(this).find(c=>c.attrs.class?.split(' ').includes(selector.slice(1)))||null}};
 Object.defineProperty(node,'firstElementChild',{get(){return this.children[0]}});
 Object.defineProperty(node,'innerHTML',{get(){const serialize=n=>'<'+n.tag+' '+Object.entries(n.attrs).map(([k,v])=>k+'="'+v+'"').join(' ')+' '+Object.entries(n.dataset).map(([k,v])=>'data-'+k.replace(/[A-Z]/g,x=>'-'+x.toLowerCase())+'="'+v+'"').join(' ')+'>'+n.textContent+n.children.map(serialize).join('')+'</'+n.tag+'>';return this.children.map(serialize).join('')},set(html){
  this.children=[];
  if(html.startsWith('<g><g class="map-leaders"')){const root=element('g');this.append(root);for(const name of ['map-leaders','map-pins','map-labels']){const group=element('g');group.setAttribute('class',name);root.append(group)}}
  else if(html.startsWith('<rect class="label"'))for(const [tag,name] of [['rect','label'],['text','map-site-name'],['circle','marker-count-bg'],['text','count']]){const child=element(tag);child.setAttribute('class',name);this.append(child)}
  else throw Error('Unexpected SVG fixture markup');
 }});return node;
}
const nodes={'#map-markers':element('g'),'#world-map':element('svg')},clicks=[],frames=[];
for(const selector of ['#site-local-clock','#site-korea-clock','#site-time-zone','#site-reference-name','#site-reference-zone'])nodes[selector]={textContent:'',removeAttribute(){}};
const sandbox={window:{matchMedia:()=>({matches:true,addEventListener(){}}),ALOHA:{esc:x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;')},AlohaPreferences:{baseSite:()=>({name:'서울',timeZone:'Asia/Seoul'}),site:()=>null},SiteTime:{read:()=>({local:'12.02 10:00',base:'12.03 03:00',iso:'2026-12-02',zoneName:'Pacific',offset:'UTC-08',baseOffset:'UTC+09'})}},AWSStoreChat:{mappable:s=>Number.isFinite(s?.lat)&&Number.isFinite(s?.lon)},document:{createElementNS:(_,tag)=>element(tag),querySelector:s=>nodes[s]||null,querySelectorAll:()=>[],addEventListener(){}},requestAnimationFrame:fn=>{frames.push(fn);return frames.length},setInterval(){}};
vm.runInNewContext(read('aws-map.js'),sandbox);
const entries=Array.from({length:9},(_,i)=>({id:'site-'+i,name:'매장'+i,lat:34+i,lon:-118+i,count:i===0?2:0,actionsKnown:true}));
sandbox.window.AWSMap.draw(entries,'site-0',id=>clicks.push(id));
while(frames.length)frames.shift()(1000);
let html=nodes['#map-markers'].innerHTML;
assert.equal((html.match(/data-map-site=/g)||[]).length,9,'zero-request stores remain visible');
assert.match(html,/매장0/);
const idle=entries.map(s=>({...s,count:0}));sandbox.window.AWSMap.draw(idle,'site-0',()=>{});
while(frames.length)frames.shift()(1000);
assert.doesNotMatch(nodes['#map-markers'].innerHTML,/needs-review/,'pending indicator disappears after resolution');
const page=read('pages/aws-native.js');
assert.match(page,/pending_actions/,'counts come from authorized API records');
assert.doesNotMatch(page,/classList\.add\('home-map-first'\)/,'the original home layout stays in place');
assert.doesNotMatch(page,/side-footer'\)\.before\(info\)/,'selected store details stay out of the sidebar');
assert.match(page,/60000/,'refresh current work without requiring a reload');
assert.match(page,/visibilitychange/);
assert.match(page,/selected-gantt/,'the original selected store card receives its schedule details');
console.log('PASS: all map stores remain visible, original home/card placement restored and background refresh retained');
const start=page.indexOf('        let refreshing=false;'),end=page.indexOf("        document.addEventListener('visibilitychange',refreshHomeActions)",start);
const refreshCode=page.slice(start,end)+'\n globalThis.refresh=refreshHomeActions;';
(async()=>{
 let resolve,calls=0,rendered=0;
 const context={document:{hidden:true},api:{sites:()=>{calls++;return new Promise(r=>resolve=r)}},navigation(){},renderMapSummary(){rendered++},AWSMap:{draw(){}},catalogue:()=>[],chosenSite:'brea',selectSite(){},setInterval(){},location:{},sites:[]};
 vm.createContext(context);vm.runInContext(refreshCode,context);
 await context.refresh();assert.equal(calls,0,'hidden tabs do not poll');context.document.hidden=false;
 const first=context.refresh();await context.refresh();assert.equal(calls,1,'slow requests cannot pile up');
 resolve([{code:'brea',pending_actions:{total:2}}]);await first;assert.equal(context.sites[0].pending_actions.total,2);assert.equal(rendered,1);
 const second=context.refresh();resolve([{code:'brea',pending_actions:{total:0}}]);await second;assert.equal(context.sites[0].pending_actions.total,0);assert.equal(rendered,2);
 console.log('PASS: automatic refresh applies new/resolved work, skips hidden tabs and deduplicates concurrent refreshes');
})().catch(e=>{console.error(e);process.exitCode=1});
