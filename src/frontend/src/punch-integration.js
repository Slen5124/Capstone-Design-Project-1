/* Narrow adapter between the independent punch screen and the existing workspaces. */
((root) => {
  const doc=root.document;
  let context=null,rows=[],controller=null,serial=0,busy=false,screen=null,panel=null,hidden=[],lastButton=null,screenHost=null;
  const text=(ko,en)=>root.AlohaI18n?.locale?.().startsWith('en')?en:ko;
  function close(force=false){
    if(!force&&screen?.hasDraft?.()&&!root.confirm(text('작성 중인 펀치 내용을 닫을까요?','Discard the unsaved punch draft?')))return false;
    screen?.destroy();screen=null;panel?.remove();panel=null;
    for(const [node,wasHidden] of hidden)if(node.isConnected)node.hidden=wasHidden;
    hidden=[];if(screenHost)delete screenHost.dataset.punchActive;screenHost=null;lastButton?.focus?.();return true;
  }
  function reset(){
    serial++;controller?.abort();controller=null;busy=false;close(true);context=null;rows=[];
    doc.querySelectorAll('[data-punch-bridge]').forEach(node=>node.remove());
  }
  function open(id){
    if(!context||!root.AlohaPunch)return;
    if(!close())return;
    const host=doc.querySelector('.work')||doc.querySelector('.field-shell main');if(!host)return;
    lastButton=doc.activeElement;panel=doc.createElement('section');panel.className='punch-page';panel.dataset.punchBridge='screen';
    screenHost=host;host.dataset.punchActive='true';
    for(const node of [...host.children])if(!node.matches('.bread,.heading,.field-title')){hidden.push([node,node.hidden]);node.hidden=true;}
    host.append(panel);
    screen=root.AlohaPunch.mount({container:panel,api:context.api,siteCode:context.site.code,role:context.role,
      tasks:context.tasks||[],tasksComplete:context.tasksComplete===true,scheduleId:context.scheduleId,language:()=>root.AlohaI18n?.locale?.()||'ko',
      onBack:()=>close(),onChange:()=>{refresh();}});
    const mounted=screen;if(id)mounted.ready.then(()=>{if(screen===mounted)mounted.open(id);}).catch(()=>{});
    panel.scrollIntoView?.({block:'start'});
  }
  function bindCards(region){region.querySelectorAll('[data-punch-open]').forEach(button=>{button.onclick=()=>open(button.dataset.punchOpen);});}
  function renderPanels(){
    if(!context)return;
    const locale=root.AlohaI18n?.locale?.()||'ko';
    const active=rows.filter(row=>!['closed','cancelled'].includes(row.status));
    const header=doc.querySelector('.head-actions');
    if(context.page==='gantt'&&header){
      let button=header.querySelector('[data-punch-entry]');
      if(!button){button=doc.createElement('button');button.type='button';button.className='secondary';button.dataset.punchEntry='';button.dataset.punchBridge='entry';header.append(button);}
      button.textContent=text('펀치리스트','Punch list')+(active.length?' · '+active.length:'');button.onclick=()=>open();
    }
    const targets=[];
    if(context.page==='field')targets.push({key:'field',anchor:doc.querySelector('#field-tasks'),before:true,items:active});
    doc.querySelectorAll('[data-punch-todos]').forEach(node=>{if(!targets.some(target=>target.key===node.dataset.punchTodos&&target.anchor))node.remove();});
    for(const target of targets){
    if(!target.anchor)continue;
    let region=doc.querySelector('[data-punch-todos="'+target.key+'"]');
    if(!region){region=doc.createElement('section');region.dataset.punchTodos=target.key;region.dataset.punchBridge='todos';region.className='punch-todos';}
    // Keep separate punch counts rather than rewriting the original Gantt task count.
    if(target.before)target.anchor.before(region);else target.anchor.append(region);
    const html='<h3>'+text('펀치리스트','Punch list')+' <small>'+target.items.length+'</small></h3>'
      +'<p>'+text('원래 주차와 관계없이 처리할 보완 항목입니다.','Open items across all schedule weeks.')+'</p>'
      +(target.items.length?root.AlohaPunch.taskCards(target.items,{language:locale,tasks:context.tasks||[]}):'<p>'+text('현재 보완 항목이 없습니다.','No open punch items.')+'</p>')
      +'<button type="button" class="secondary" data-punch-all>'+text('펀치리스트 전체 보기','View all punch items')+'</button>';
    if(region.innerHTML!==html){region.innerHTML=html;bindCards(region);region.querySelector('[data-punch-all]').onclick=()=>open();}
    }
  }
  async function refresh(){
    if(!context||busy||doc.hidden)return;
    const c=context,version=serial;busy=true;controller?.abort();controller=new AbortController();const signal=controller.signal;
    try{
      const base='/sites/'+encodeURIComponent(c.site.code)+'/punch-items',mine=c.role==='field',combined=[],seen=new Set();let offset=0,identity='';
      while(true){
        const query=new URLSearchParams(mine?{mine:'true'}:{});if(offset){query.set('offset',String(offset));query.set('limit','200');}
        const data=await c.api.request(base+(query.size?'?'+query:''),{signal});
        if(version!==serial||signal.aborted)return;
        const nextIdentity=JSON.stringify([data.user_id,data.role]);
        if(offset&&nextIdentity!==identity)throw Object.assign(Error('Account changed'),{status:403});identity=nextIdentity;
        const batch=data.items||[];for(const item of batch){if(seen.has(item.id))throw Error('Punch list changed during paging. Retry.');seen.add(item.id);combined.push(item);}
        if(!data.has_more)break;
        if(!batch.length||combined.length>=20000)throw Error('Punch list could not be fully loaded.');offset+=batch.length;
      }
      rows=combined;renderPanels();doc.querySelector('[data-punch-load-error]')?.remove();
    }catch(error){
      if(version!==serial||signal.aborted||error.name==='AbortError')return;
      if(error.status===401||error.status===403){reset();return;}
      const host=doc.querySelector('[data-punch-todos]')||doc.querySelector('.head-actions');
      if(host&&!host.querySelector('[data-punch-load-error]')){const note=doc.createElement('p');note.dataset.punchLoadError='';note.dataset.punchBridge='error';note.setAttribute('role','status');note.textContent=text('펀치리스트를 불러오지 못했습니다. 다음 조회에서 다시 시도합니다.','Punch list unavailable. Retrying on the next refresh.');host.append(note);}
    }finally{if(version===serial)busy=false;}
  }
  function update(next){
    if(!next.ready||!['hq','field'].includes(next.role)||!['gantt','field'].includes(next.page)||!next.site?.code){reset();return;}
    const changed=!context||context.api!==next.api||context.site.code!==next.site.code||context.scheduleId!==next.scheduleId||context.role!==next.role||context.page!==next.page;
    if(changed)reset();context=next;renderPanels();if(changed)refresh();
  }
  root.AlohaPunchIntegration={update,renderPanels,reset,open,isOpen:()=>!!screen,hasDraft:()=>!!screen?.hasDraft?.()};
  root.addEventListener('aloha:route-before',event=>{
    if(screen?.hasDraft?.()&&!event.detail?.identityChanged){event.preventDefault();return;}
    reset();
  });
  root.addEventListener('pagehide',reset);
  root.addEventListener('focus',refresh);
  doc.addEventListener('visibilitychange',()=>{if(!doc.hidden)refresh();});
  doc.addEventListener('aloha:language-changed',()=>{renderPanels();});
  setInterval(()=>{if(!screen)refresh();},15000);
})(typeof window==='undefined'?globalThis:window);
