/* Map geometry and clocks reused from the final FE, with API connection state. */
window.AWSMap=(()=>{let sites=[],selected,onSelectSite=()=>{},region='world',camera=null;const esc=window.ALOHA.esc;
const regions={world:[0,0,1000,500],north:[0,0,520,260],south:[100,150,520,260],europe:[400,0,360,180],africa:[300,100,500,250],asia:[400,0,600,300],oceania:[550,165,450,225]};
const labels={world:['세계','World'],north:['북미','North America'],south:['남미','South America'],europe:['유럽','Europe'],africa:['아프리카','Africa'],asia:['아시아','Asia'],oceania:['오세아니아','Oceania']};
let displayedCamera=null,cameraTween=null,lastCameraGoal=regions.world.slice();
function view(){return displayedCamera||camera||regions[region]}
function goalView(){return camera||regions[region]}
function stopCameraMotion(){
  if(!cameraTween)return;
  camera=view().slice();displayedCamera=camera.slice();lastCameraGoal=camera.slice();cameraTween=null;
}
function moveCamera(x,y,width,immediate=false){
  width=Math.max(24,Math.min(1000,width));const height=width/2;
  camera=[Math.max(-width/2,Math.min(1000-width/2,x)),Math.max(-height/2,Math.min(500-height/2,y)),width,height];
  if(immediate){cameraTween=null;lastCameraGoal=camera.slice()}
  render();
}
function point(site){const [vx,vy,vw,vh]=view();return {x:(((site.lon+180)*1000/360)-vx)*1000/vw,y:(((90-site.lat)*500/180)-vy)*500/vh}}
function visibleBounds(svg,stage){
  if(!svg?.getScreenCTM||!stage?.getBoundingClientRect)return {left:0,top:0,right:1000,bottom:500};
  const matrix=svg.getScreenCTM();if(!matrix)return {left:0,top:0,right:1000,bottom:500};
  const s=stage.getBoundingClientRect(),r=svg.getBoundingClientRect(),inverse=matrix.inverse(),[vx,vy,vw,vh]=view();
  const toPoint=(x,y)=>{const p=svg.createSVGPoint();p.x=x;p.y=y;const q=p.matrixTransform(inverse);return {x:(q.x-vx)*1000/vw,y:(q.y-vy)*500/vh}};
  const a=toPoint(Math.max(s.left,r.left),Math.max(s.top,r.top)),b=toPoint(Math.min(s.right,r.right),Math.min(s.bottom,r.bottom));
  return {left:a.x,top:a.y,right:b.x,bottom:b.y};
}
function layout(items,bounds,unit=1,previous=new Map()){
  const occupied=[],pins=items.map(point);
  const blocked=(left,top,width,height)=>occupied.some(b=>left<b.left+b.width+7*unit&&left+width+7*unit>b.left&&top<b.top+b.height+7*unit&&top+height+7*unit>b.top)||pins.some(p=>p.x>left-6*unit&&p.x<left+width+6*unit&&p.y>top-6*unit&&p.y<top+height+6*unit);
  return items.map(site=>{
    const {x,y}=point(site),width=Math.min(350,Math.max(110,Array.from(site.name).length*14+34+(site.count?22:0)))*unit,height=32*unit;
    let best=null;
    const prior=previous.get(site.id);
    if(prior){
      const ratio=unit/prior.unit,left=Math.max(bounds.left+8*unit,Math.min(bounds.right-width-8*unit,x+(prior.left-prior.x)*ratio)),top=Math.max(bounds.top+8*unit,Math.min(bounds.bottom-height-8*unit,y+(prior.top-prior.y)*ratio));
      if(!blocked(left,top,width,height))best={left,top,width,height,score:0};
    }
    for(let radius=16*unit;!best&&radius<=480*unit;radius+=29*unit){
      for(let a=0;a<16;a++){
        const angle=a*Math.PI/8,left=Math.max(bounds.left+8*unit,Math.min(bounds.right-width-8*unit,x+Math.cos(angle)*radius-(Math.cos(angle)<0?width:0))),top=Math.max(bounds.top+8*unit,Math.min(bounds.bottom-height-8*unit,y+Math.sin(angle)*radius-height/2));
        if(blocked(left,top,width,height))continue;
        const score=Math.hypot(left+width/2-x,top+height/2-y);
        if(!best||score<best.score)best={left,top,width,height,score};
      }
      if(best)break;
    }
    best??={left:Math.max(bounds.left+8*unit,Math.min(bounds.right-width-8*unit,x+10*unit)),top:Math.max(bounds.top+8*unit,Math.min(bounds.bottom-height-8*unit,y+10*unit)),width,height};occupied.push(best);return {site,x,y,unit,...best};
  });
}
function crossesBox(a,b,box){
  let entry=0,exit=1;
  for(const [axis,low,high] of [['x',box.left,box.left+box.width],['y',box.top,box.top+box.height]]){
    const delta=b[axis]-a[axis];
    if(Math.abs(delta)<1e-8){if(a[axis]<=low||a[axis]>=high)return false;continue}
    const first=(low-a[axis])/delta,last=(high-a[axis])/delta;
    entry=Math.max(entry,Math.min(first,last));exit=Math.min(exit,Math.max(first,last));
    if(entry>=exit-1e-8)return false;
  }
  return entry<1-1e-8&&exit>1e-8;
}
function leaderPoints(pin,box,boxes,unit=1){
  const target={x:Math.max(box.left,Math.min(box.left+box.width,pin.x)),y:Math.max(box.top,Math.min(box.top+box.height,pin.y))};
  if(target.x===pin.x&&target.y===pin.y)return [];
  const obstacles=boxes.map(b=>{const gap=b===box?0:3*unit;return {left:b.left-gap,top:b.top-gap,width:b.width+2*gap,height:b.height+2*gap}});
  const clear=(a,b)=>!obstacles.some(obstacle=>crossesBox(a,b,obstacle));
  if(clear(pin,target))return [pin,target];
  // The shortest visible route bends only at rectangle corners; normal leaders stay straight.
  const nodes=[pin,target,...obstacles.flatMap(b=>[{x:b.left,y:b.top},{x:b.left+b.width,y:b.top},{x:b.left,y:b.top+b.height},{x:b.left+b.width,y:b.top+b.height}])];
  const distances=nodes.map(()=>Infinity),previous=nodes.map(()=>-1),visited=new Set();distances[0]=0;
  for(let step=0;step<nodes.length;step++){
    let next=-1,best=Infinity;
    for(let i=0;i<nodes.length;i++)if(!visited.has(i)){
      const score=distances[i]+Math.hypot(nodes[i].x-target.x,nodes[i].y-target.y);
      if(score<best){next=i;best=score}
    }
    if(next<0)break;
    if(next===1){const route=[];for(let i=1;i>=0;i=previous[i])route.unshift(nodes[i]);return route}
    visited.add(next);
    for(let i=1;i<nodes.length;i++)if(!visited.has(i)&&clear(nodes[next],nodes[i])){
      const distance=distances[next]+Math.hypot(nodes[next].x-nodes[i].x,nodes[next].y-nodes[i].y);
      if(distance<distances[i]){distances[i]=distance;previous[i]=next}
    }
  }
  return [];
}
function setupControls(){
  const svg=document.querySelector('#world-map'),stage=document.querySelector('#map-stage');if(!svg||!stage||document.querySelector('#map-regions'))return;
  const nav=document.createElement('nav');nav.id='map-regions';nav.className='map-regions';nav.setAttribute('aria-label','지도 지역');stage.parentNode.insertBefore(nav,stage);
  nav.onclick=e=>{const button=e.target.closest('[data-map-region]');if(button){region=button.dataset.mapRegion;camera=null;render();nav.querySelector(`[data-map-region="${region}"]`)?.focus();}};
  const controls=document.createElement('div');controls.className='map-zoom-controls';stage.append(controls);
  const toMap=(x,y)=>{const p=svg.createSVGPoint();p.x=x;p.y=y;return p.matrixTransform(svg.getScreenCTM().inverse())};
  const zoom=(factor,x,y,immediate=false)=>{const [ax,ay,aw,ah]=view(),[vx,vy,w,h]=goalView(),next=Math.max(24,Math.min(1000,w*factor)),fx=(x-ax)/aw,fy=(y-ay)/ah;moveCamera(vx+fx*(w-next),vy+fy*(h-next/2),next,immediate)};
  controls.onclick=e=>{const button=e.target.closest('[data-map-zoom]');if(!button)return;const [x,y,w,h]=view();if(button.dataset.mapZoom==='reset')camera=null,render();else zoom(button.dataset.mapZoom==='in'?0.7:1/0.7,x+w/2,y+h/2);controls.querySelector(`[data-map-zoom="${button.dataset.mapZoom}"]`)?.focus()};
  svg.addEventListener('wheel',e=>{e.preventDefault();stopCameraMotion();const p=toMap(e.clientX,e.clientY);zoom(Math.exp(Math.max(-1,Math.min(1,e.deltaY*0.002))),p.x,p.y,true)},{passive:false});
  const pointers=new Map();let dragged=false,suppressUntil=0;
  svg.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'&&e.button!==0)return;if(!pointers.size)stopCameraMotion();pointers.set(e.pointerId,{x:e.clientX,y:e.clientY,startX:e.clientX,startY:e.clientY});if(pointers.size===1){dragged=false;suppressUntil=0}else{dragged=true;for(const id of pointers.keys())svg.setPointerCapture(id)}});
  svg.addEventListener('pointermove',e=>{
    const old=pointers.get(e.pointerId);if(!old)return;
    const before=[...pointers.values()].map(p=>({...p}));pointers.set(e.pointerId,{...old,x:e.clientX,y:e.clientY});const after=[...pointers.values()];
    if(after.length>=2){const mid=p=>({x:(p[0].x+p[1].x)/2,y:(p[0].y+p[1].y)/2}),distance=p=>Math.hypot(p[0].x-p[1].x,p[0].y-p[1].y),a=mid(before),b=mid(after),d=distance(after);if(!d)return;const anchor=toMap(a.x,a.y),now=toMap(b.x,b.y),[ax,ay,aw,ah]=view(),[vx,vy,w,h]=goalView(),next=Math.max(24,Math.min(1000,w*distance(before)/d));moveCamera(vx+(anchor.x-ax)/aw*w-(now.x-ax)/aw*next,vy+(anchor.y-ay)/ah*h-(now.y-ay)/ah*(next/2),next,true);return}
    if(!dragged&&Math.hypot(e.clientX-old.startX,e.clientY-old.startY)<4)return;
    if(!dragged){dragged=true;svg.setPointerCapture(e.pointerId)}
    const a=toMap(old.x,old.y),b=toMap(e.clientX,e.clientY),[x,y,w]=goalView(),ratio=w/view()[2];moveCamera(x+(a.x-b.x)*ratio,y+(a.y-b.y)*ratio,w,true);
  });
  const release=e=>{if(dragged){suppressUntil=Date.now()+500}pointers.delete(e.pointerId)};
  svg.addEventListener('pointerup',release);svg.addEventListener('pointercancel',release);svg.addEventListener('lostpointercapture',e=>{if(e.target===svg)release(e)});
  svg.addEventListener('click',e=>{if(Date.now()<suppressUntil){e.preventDefault();e.stopImmediatePropagation()}},true);
  svg.addEventListener('click',e=>{if(region!=='world'||camera||e.target.closest('[data-map-site],[data-map-pin]')||e.target.tagName.toLowerCase()!=='path')return;const q=toMap(e.clientX,e.clientY);const lon=q.x*360/1000-180,lat=90-q.y*180/500;let r=null;if(lon< -30)r=lat>=12?'north':'south';else if(lon<50&&lat<36&&lat> -36)r='africa';else if(lon<65&&lat>=36)r='europe';else if(lon>=110&&lat< -10)r='oceania';else if(lon>=25&&lat> -12)r='asia';if(r){region=r;camera=null;render();}});
  stage.addEventListener('scroll',render,{passive:true});window.addEventListener('resize',render);
}
let mapFrame=0,layoutDirty=false,markerLayer=null;
const markerRows=new Map(),placementCache=new Map(),motionPreference=window.matchMedia('(prefers-reduced-motion: reduce)');
function render(){
  const svg=document.querySelector('#world-map');if(!svg)return;
  const goal=goalView();
  if(goal.some((value,i)=>value!==lastCameraGoal[i])){
    cameraTween={from:(displayedCamera||lastCameraGoal).slice(),to:goal.slice(),started:performance.now()};
    displayedCamera=cameraTween.from;lastCameraGoal=goal.slice();
  }
  layoutDirty=true;scheduleMapFrame();
}
function easeView(from,to,elapsed){
  const t=Math.max(0,Math.min(1,elapsed/160)),ease=1-(1-t)**3;
  return {value:from.map((value,i)=>value+(to[i]-value)*ease),done:t===1};
}
function scheduleMapFrame(){if(!mapFrame)mapFrame=requestAnimationFrame(mapFrameStep)}
function mapFrameStep(now){
  mapFrame=0;
  if(cameraTween){
    const state=motionPreference.matches||document.hidden?{value:cameraTween.to,done:true}:easeView(cameraTween.from,cameraTween.to,now-cameraTween.started);
    displayedCamera=state.value;layoutDirty=true;if(state.done)cameraTween=null;
  }
  if(layoutDirty){if(!cameraTween)displayedCamera=goalView().slice();layoutDirty=false;document.querySelector('#world-map')?.setAttribute('viewBox',view().join(' '));paintMap(now)}
  if(renderRows(now)||cameraTween)scheduleMapFrame();
}
function attribute(node,key,value){value=String(value);if(node.getAttribute(key)!==value)node.setAttribute(key,value)}
function paintMap(now){
  const svg=document.querySelector('#world-map'),markers=document.querySelector('#map-markers'),nav=document.querySelector('#map-regions');if(!svg||!markers)return;
  const en=!!window.AlohaI18n?.locale().startsWith('en');
  if(nav){
    if(nav.dataset.mapLanguage!==String(en)){nav.innerHTML=Object.entries(labels).map(([key,n])=>`<button type="button" data-map-region="${key}">${n[en?1:0]}</button>`).join('');nav.dataset.mapLanguage=String(en)}
    nav.querySelectorAll('[data-map-region]').forEach(b=>attribute(b,'aria-pressed',b.dataset.mapRegion===region));
  }
  const controls=document.querySelector('.map-zoom-controls');
  if(controls&&controls.dataset.mapLanguage!==String(en)){controls.innerHTML=`<button type="button" data-map-zoom="in" aria-label="${en?'Zoom in':'지도 확대'}">+</button><button type="button" data-map-zoom="out" aria-label="${en?'Zoom out':'지도 축소'}">−</button><button type="button" data-map-zoom="reset" aria-label="${en?'Reset map':'지도 초기화'}"><svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" style="display:block;margin:auto"><circle cx="12" cy="12" r="9"></circle><path d="M3 12h18M12 3c-2.5 2.5-4 5.5-4 9s1.5 6.5 4 9m0-18c2.5 2.5 4 5.5 4 9s-1.5 6.5-4 9M5 7.5h14M5 16.5h14"></path></svg></button>`;controls.dataset.mapLanguage=String(en)}
  const bounds=visibleBounds(svg,document.querySelector('#map-stage')),[x,y,w]=view(),scale=w/1000;
  const matrix=svg.getScreenCTM(),pixels=matrix?Math.hypot(matrix.a,matrix.b)*scale:0,unit=window.innerWidth<=950&&pixels>0?1/pixels:1;
  const visible=sites.filter(AWSStoreChat.mappable).filter(s=>{const p=point(s);return p.x>=bounds.left&&p.x<=bounds.right&&p.y>=bounds.top&&p.y<=bounds.bottom});
  const placed=layout(visible,bounds,unit,placementCache),alive=new Set(placed.map(p=>p.site.id));
  if(markerLayer?.parentNode!==markers){markers.innerHTML='<g><g class="map-leaders" pointer-events="none"></g><g class="map-pins"></g><g class="map-labels"></g></g>';markerLayer=markers.firstElementChild;markerRows.clear()}
  attribute(markerLayer,'transform',`translate(${x} ${y}) scale(${scale})`);
  for(const [id,row] of markerRows)if(!alive.has(id)){row.label.remove();row.line.remove();row.pin.remove();markerRows.delete(id)}
  const allIds=new Set(sites.map(s=>s.id));for(const id of placementCache.keys())if(!allIds.has(id))placementCache.delete(id);
  for(const p of placed){
    const {site,width,height}=p,active=site.id===selected,target={x:p.left-p.x,y:p.top-p.y};
    let row=markerRows.get(site.id);
    if(!row){
      const create=tag=>document.createElementNS('http://www.w3.org/2000/svg',tag);
      const label=create('g'),line=create('path'),pin=create('circle');
      line.setAttribute('class','marker-line');label.dataset.mapSite=site.id;label.setAttribute('role','button');label.setAttribute('tabindex','0');pin.dataset.mapPin=site.id;
      label.innerHTML='<rect class="label"/><text class="map-site-name"/><circle class="marker-count-bg"/><text class="count" text-anchor="middle"/>';
      label.onclick=pin.onclick=()=>onSelectSite(site.id);label.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();onSelectSite(site.id)}};
      markerLayer.querySelector('.map-leaders').append(line);markerLayer.querySelector('.map-pins').append(pin);markerLayer.querySelector('.map-labels').append(label);
      row={label,line,pin,box:label.children[0],nameNode:label.children[1],badge:label.children[2],countNode:label.children[3],offset:target,from:target,goal:target,started:now};markerRows.set(site.id,row);
    }else{
      const ratio=unit/row.p.unit;
      if(ratio!==1)for(const key of ['offset','from','goal'])row[key]={x:row[key].x*ratio,y:row[key].y*ratio};
      if(Math.abs(row.goal.x-target.x)>.1*unit||Math.abs(row.goal.y-target.y)>.1*unit){row.from={...row.offset};row.goal=target;row.started=now}
    }
    row.p=p;placementCache.set(site.id,p);
    attribute(row.label,'class',`map-site${active?' selected':''}${site.count?' needs-review':''}`);attribute(row.label,'aria-pressed',active);attribute(row.label,'aria-label',site.name+' 매장 선택');
    attribute(row.box,'width',width);attribute(row.box,'height',height);attribute(row.box,'rx',5*unit);
    if(row.name!==site.name){row.name=site.name;row.nameNode.textContent=site.name}
    attribute(row.nameNode,'x',10*unit);attribute(row.nameNode,'y',22*unit);attribute(row.nameNode,'font-size',14*unit);row.nameNode.style.fontSize=14*unit+'px';
    for(const node of [row.badge,row.countNode])attribute(node,'display',site.count?'inline':'none');
    attribute(row.badge,'cx',width-17*unit);attribute(row.badge,'cy',16*unit);attribute(row.badge,'r',11*unit);
    if(row.countNode.textContent!==String(site.count||0))row.countNode.textContent=site.count||0;
    attribute(row.countNode,'x',width-17*unit);attribute(row.countNode,'y',20*unit);row.countNode.style.fontSize=12*unit+'px';
    attribute(row.pin,'class',`map-pin${active?' selected':''}`);attribute(row.pin,'cx',p.x);attribute(row.pin,'cy',p.y);attribute(row.pin,'r',(active?6:4)*unit);
  }
}
function easeOffset(from,to,elapsed){
  const t=Math.max(0,Math.min(1,elapsed/180)),ease=1-(1-t)**3;
  return{x:from.x+(to.x-from.x)*ease,y:from.y+(to.y-from.y)*ease,done:t===1};
}
function renderRows(now){
  let moving=false;const positions=[];
  for(const row of markerRows.values()){
    const value=motionPreference.matches||document.hidden?{...row.goal,done:true}:easeOffset(row.from,row.goal,now-row.started);
    row.offset={x:value.x,y:value.y};if(!value.done&&(Math.abs(row.from.x-row.goal.x)>.01||Math.abs(row.from.y-row.goal.y)>.01))moving=true;
    const {x,y,width,height}=row.p,left=x+value.x,top=y+value.y;
    attribute(row.label,'transform',`translate(${left} ${top})`);
    positions.push({row,x,y,left,top,width,height});
  }
  for(const box of positions){
    const route=leaderPoints({x:box.x,y:box.y},box,positions,box.row.p.unit);
    attribute(box.row.line,'d',route.map((p,i)=>(i?'L':'M')+p.x+','+p.y).join(''));
  }
  return moving;
}
motionPreference.addEventListener?.('change',render);
function updateMapClock(site = sites.find(item => item.id === selected)) {
  const base = window.AlohaPreferences.baseSite();
  const zone = window.AlohaPreferences.site(site?.id)?.timeZone || site?.timeZone;
  const clock = window.SiteTime.read(zone, new Date(), base.timeZone);
  const localTime = document.querySelector('#site-local-clock');
  const koreaTime = document.querySelector('#site-korea-clock');
  if(!localTime||!koreaTime)return;
  localTime.textContent = clock.local || '시간대 미설정';
  if (clock.local) localTime.dateTime = clock.iso;
  else localTime.removeAttribute('datetime');
  koreaTime.textContent = clock.base;
  koreaTime.dateTime = clock.iso;
  document.querySelector('#site-time-zone').textContent = [clock.zoneName, clock.offset].filter(Boolean).join(' · ');
  document.querySelector('#site-reference-name').textContent = '기준 · ' + base.name;
  document.querySelector('#site-reference-zone').textContent = base.timeZone + ' · ' + clock.baseOffset;
  const mapClock=document.querySelector('#map-local-clock');
  if(mapClock)mapClock.textContent = clock.local ? '현지 ' + clock.local : '현지 시간대 미설정';
}

function draw(items,id,onSelect){sites=items;selected=id;onSelectSite=onSelect;setupControls();render();updateMapClock();}
function tick(){if(sites.length)updateMapClock()}setInterval(tick,30000);document.addEventListener('aloha:settings-changed',tick);document.addEventListener('visibilitychange',tick);document.addEventListener('aloha:language-changed',()=>{render();tick()});return{draw};})();
