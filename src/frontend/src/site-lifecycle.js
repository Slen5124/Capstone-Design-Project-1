/* Site list organization and explicit, audited close/restore actions. */
((root)=>{
  const groupSites=sites=>({active:sites.filter(s=>!s.deletion_requested_at&&s.lifecycle_status!=='closed'),closed:sites.filter(s=>!s.deletion_requested_at&&s.lifecycle_status==='closed'),deleted:sites.filter(s=>s.deletion_requested_at)});
  const summaryText=s=>`공정표 ${s.schedule_version||'없음'} / 종료일 ${s.planned_finish||'미확인'} / 현지 오늘 ${s.local_today}\n전체 ${s.total_tasks}개 · 완료 확인 ${s.confirmed_tasks}개 · 미완료 ${s.unfinished_tasks}개 · 미결 요청 ${s.pending_change_requests}개\n`+
    (s.all_tasks_confirmed?'전체 작업 완료 확인':s.period_ended?'간트 기간 경과 (미완료 작업은 그대로 보존)':'종료 조건 미충족 또는 일정 확인 필요');
  let context,dialog,generation=0;
  const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;};
  const button=(text,fn,cls='')=>{const b=el('button',text,cls);b.type='button';b.onclick=fn;return b;};
  function shell(title){
    if(!dialog){dialog=el('dialog',null,'site-lifecycle-dialog');document.body.append(dialog);dialog.addEventListener('close',()=>generation++);}
    generation++;dialog.replaceChildren();
    const bar=el('header'),h=el('h2',title);h.id='site-lifecycle-title';bar.append(h,button('닫기',()=>dialog.close()));dialog.append(bar);
    dialog.setAttribute('aria-labelledby',h.id);
    const body=el('div',null,'site-lifecycle-body');dialog.append(body);
    const error=el('p',null,'site-lifecycle-error');error.setAttribute('role','alert');dialog.append(error);
    if(!dialog.open)dialog.showModal();
    return {body,error};
  }
  async function action(ui,fn){
    ui.error.textContent='';const controls=[...dialog.querySelectorAll('button,select,textarea,input')].map(e=>[e,e.disabled]);controls.forEach(([e])=>e.disabled=true);
    try{await fn();}catch(e){if(dialog.open)ui.error.textContent=e.message||'요청을 처리하지 못했습니다.';}
    finally{controls.forEach(([e,disabled])=>e.disabled=disabled);}
  }
  function reason(body,labelText,required=false){
    const label=el('label',labelText),field=el('textarea');field.id='site-lifecycle-reason';label.htmlFor=field.id;field.maxLength=2000;field.rows=3;field.required=required;body.append(label,field);return field;
  }
  const endpoint=(ctx,code)=>ctx.api.site(code)+'/lifecycle';
  async function changed(ctx){await ctx.refresh();dialog.close();}
  function nameConfirmation(body,name){
    const label=el('label','매장 이름을 그대로 입력하세요: '+name),input=el('input');
    input.id='site-confirmation-name';input.required=true;input.autocomplete='off';label.htmlFor=input.id;body.append(label,input);return input;
  }
  function requireName(input,name,confirm){
    const valid=()=>input.value.trim()===name;
    input.oninput=()=>confirm.disabled=!valid();input.oninput();return valid;
  }
  function closeConfirmation(ctx,code,state,second=false,activeOnly=false){
    const ui=shell(second?'조건 밖 종료 재확인':'종료 매장으로 이동');
    ui.body.append(el('h3',state.site_name),el('pre',summaryText(state)));
    ui.body.append(el('p',second?'기간 종료나 전체 완료 조건을 충족하지 않습니다. 그래도 종료 목록으로 이동할까요?':'이 매장을 진행 목록에서 종료 목록으로 이동할까요?'));
    ui.body.append(el('p','공정표·작업·사진·검토 이력과 기존 권한은 보존합니다. 진행 목록으로 다시 올리려면 복구 신청과 중앙관리자 승인이 필요합니다.'));
    const input=reason(ui.body,second?'종료 사유 (필수)':'종료 사유 (선택)',second);
    const name=nameConfirmation(ui.body,state.site_name);
    const confirm=button(!state.eligible&&!second?'계속 확인':second?'내용 확인 후 종료':'확인, 종료로 이동',()=>{
      if(!validName())return;
      if(!state.eligible&&!second)return closeConfirmation(ctx,code,state,true,activeOnly);
      if(second&&!input.value.trim()){input.reportValidity();return;}
      return action(ui,async()=>{await ctx.api.request(endpoint(ctx,code)+'/close',{method:'POST',body:{id:crypto.randomUUID(),confirmation_name:name.value.trim(),summary_digest:state.summary_digest,confirmed:true,override_confirmed:second,reason:input.value.trim()}});await changed(ctx);});
    },'primary');
    const validName=requireName(name,state.site_name,confirm);
    ui.body.append(button('취소',()=>manager(ctx,code,activeOnly)),confirm);
  }
  function deleteConfirmation(ctx,code,state,second=false,activeOnly=false){
    const ui=shell('매장 삭제 · 7일 보관');
    ui.body.append(el('h3',state.site_name),el('p','삭제하면 지도와 일반 매장 목록에서 즉시 숨겨지고 자료 접근이 중단됩니다. 7일 안에는 삭제를 취소할 수 있습니다.'));
    ui.body.append(el('p','7일이 지나면 이 매장의 작업·사진·보고서와 저장 파일을 영구 삭제합니다. 다른 매장과 공유하는 자료는 보존합니다. 종료 이력을 계속 보관하려면 삭제 대신 종료를 선택하세요.'));
    const name=nameConfirmation(ui.body,state.site_name);
    const confirm=button('삭제 요청 · 7일 후 영구 삭제',()=>{
      if(!validName())return;
      return action(ui,async()=>{await ctx.api.request(endpoint(ctx,code)+'/delete',{method:'POST',body:{id:crypto.randomUUID(),confirmation_name:name.value.trim(),summary_digest:state.summary_digest}});await changed(ctx);});
    },'danger');
    const validName=requireName(name,state.site_name,confirm);
    ui.body.append(button('취소',()=>manager(ctx,code,activeOnly)),confirm);
  }
  function restoreDecision(ctx,code,item,outcome){
    const ui=shell(outcome==='approve'?'매장 복구 승인':'복구 신청 반려');
    ui.body.append(el('p',item.reason),el('p',outcome==='approve'?'승인하면 진행 매장 목록으로 돌아갑니다.':'반려 사유를 신청자에게 남깁니다.'));
    const body=reason(ui.body,outcome==='approve'?'검토 의견 (선택)':'반려 사유 (필수)',outcome==='reject');
    ui.body.append(button('취소',()=>manager(ctx,code)),button(outcome==='approve'?'확인, 복구 승인':'반려 처리',()=>{
      if(outcome==='reject'&&!body.value.trim()){body.reportValidity();return;}
      action(ui,async()=>{await ctx.api.request(endpoint(ctx,code)+'/restore-requests/'+encodeURIComponent(item.id)+'/decision',{method:'POST',body:{outcome,body:body.value.trim()}});await changed(ctx);});
    },'primary'));
  }
  async function manager(ctx=context,selected,activeOnly=false){
    if(!ctx)return;
    const grouped=groupSites(ctx.sites),trash=activeOnly==='deleted';
    const managed=trash?grouped.deleted:activeOnly?grouped.active:grouped.closed;
    const ui=shell(trash?'삭제 대기 매장 관리':activeOnly?'진행 중인 매장 관리':'종료 매장 관리'),select=el('select');select.setAttribute('aria-label','관리할 매장');
    if(ctx.session.role==='hq'&&(trash||grouped.deleted.length))ui.body.append(button(trash?'매장 관리로 돌아가기':'삭제 대기 ('+grouped.deleted.length+')',()=>manager(ctx,undefined,trash?false:'deleted')));
    for(const site of managed){const option=el('option',(trash?'[삭제 대기] ':site.lifecycle_status==='closed'?'[종료] ':'[진행] ')+site.name);option.value=site.code;select.append(option);}
    const manageable=ctx.session.role==='hq'?managed.filter(s=>s.role==='hq'):[];
    select.value=managed.find(s=>s.code===selected)?.code||manageable.find(s=>s.code===ctx.session.site_code)?.code||manageable[0]?.code||managed.find(s=>s.code===ctx.session.site_code)?.code||managed[0]?.code;
    const panel=el('section');ui.body.append(select,panel);
    if(!managed.length){select.disabled=true;panel.append(el('p',trash?'삭제 대기 중인 매장이 없습니다.':activeOnly?'진행 중인 매장이 없습니다.':'종료된 매장이 없습니다.'));return;}
    const load=async()=>{
      const turn=++generation,code=select.value;panel.replaceChildren(el('p','매장 상태 확인 중…'));ui.error.textContent='';
      try{
        const state=await ctx.api.request(endpoint(ctx,code));if(turn!==generation||!dialog.open)return;
        panel.replaceChildren(el('h3',state.site_name),el('pre',summaryText(state)));
        if(state.deletion){
          panel.append(el('p','삭제 대기 · 영구 삭제 예정: '+new Date(state.deletion.purge_at).toLocaleString('ko-KR')));
          panel.append(el('p','보관 기간 안에 취소하면 삭제 전 매장 상태로 돌아갑니다. 기한이 지난 자료는 복구할 수 없습니다.'));
          if(state.can_delete)panel.append(button('삭제 취소 · 매장 복구',()=>action(ui,async()=>{
            await ctx.api.request(endpoint(ctx,code)+'/cancel-deletion',{method:'POST',body:{id:state.deletion.id,confirmation_name:state.site_name}});await changed(ctx);
          }),'primary'));
          return;
        }else if(state.status==='active'){
          panel.append(el('p',!state.can_close?'이 매장을 종료할 권한이 없습니다. 종료 권한이 있는 다른 매장을 선택해 주세요.':state.eligible?'종료 후보입니다. 확인 후 종료 목록으로 이동할 수 있습니다.':'종료 조건 밖의 이동에는 한 번 더 확인하고 사유를 남겨야 합니다.'));
          if(state.can_close)panel.append(button('종료 매장으로 이동',()=>closeConfirmation(ctx,code,state,false,activeOnly),'primary'));
        }else{
          panel.append(el('p','종료 매장입니다. 기존 자료는 매장 링크에서 계속 조회할 수 있습니다.'));
          if(state.restore_pending)panel.append(el('p','복구 신청 처리 대기'));
          else if(['hq','field'].includes(ctx.session.role)){
            const input=reason(panel,'복구 신청 사유',true);
            panel.append(button('복구 신청',()=>{
              if(!input.value.trim()){input.reportValidity();return;}
              action(ui,async()=>{await ctx.api.request(endpoint(ctx,code)+'/restore-requests',{method:'POST',body:{id:crypto.randomUUID(),reason:input.value.trim()}});await manager(ctx,code);});
            },'primary'));
          }
        }
        if(state.can_delete)panel.append(button('매장 삭제…',()=>deleteConfirmation(ctx,code,state,false,activeOnly),'danger'));
        for(const item of state.requests.filter(r=>r.kind==='restore'&&r.status==='pending')){
          const row=el('section',null,'site-lifecycle-request');row.append(el('h4','복구 신청'),el('p',item.reason));
          if(state.can_approve_restoration)row.append(button('승인',()=>restoreDecision(ctx,code,item,'approve'),'primary'),button('반려',()=>restoreDecision(ctx,code,item,'reject')));
          else row.append(el('p','중앙관리자 승인 대기'));
          panel.append(row);
        }
        if(state.requests.length){
          const history=el('details');history.append(el('summary','종료·복구 이력'));
          const names={applied:'종료 이동',pending:'복구 신청 대기',approved:'복구 승인',rejected:'복구 반려'};
          for(const item of state.requests.slice(0,10))history.append(el('p',`${names[item.status]||item.status} · ${String(item.created_at).slice(0,10)} · ${item.reason}${item.decision_body?' / '+item.decision_body:''}`));
          panel.append(history);
        }
      }catch(e){if(turn===generation&&dialog.open){panel.replaceChildren();ui.error.textContent=e.message;}}
    };
    select.onchange=load;await load();
  }
  function closedList(ctx,closed){
    const list=el('nav');list.setAttribute('aria-label','종료 매장 목록');
    list.className='closed-site-links';
    for(const site of closed){
      const entry=ctx.catalogue.find(s=>s.code===site.code||s.id===site.code)||{id:site.code,name:site.name};
      const a=el('a',null,'site'),name=el('span',window.AWSStoreChat?.displayName?.(entry,window.AlohaI18n?.locale?.())||entry.name,'site-name');name.dataset.siteNameId=entry.id;a.append(name);
      const count=Number(site.pending_actions?.task_count)||0;
      a.href=ctx.link(count>0?'01-hq-review.html':'00-site-overview.html',null,entry.id);
      if(count>0){a.href+=(a.href.includes('?')?'&':'?')+'scope=pending&filter=review&range=all';const badge=el('span',String(count),'pending-badge');badge.setAttribute('aria-label','확인 필요 '+count+'개 작업');a.append(badge);}
      list.append(a);
    }
    if(!closed.length)list.append(el('p','종료된 매장이 없습니다.'));
    return list;
  }
  function closedMenu(){
    const ctx=context,closed=groupSites(ctx.sites).closed,ui=shell('종료 매장 ('+closed.length+')');
    ui.body.append(closedList(ctx,closed));
    if(ctx.session.role==='hq')ui.body.append(button('종료 매장 관리',()=>manager(context)));
    else if(closed.length)ui.body.append(button('복구 신청·처리 상태',()=>manager(context,closed[0].code)));
  }
  function activeSiteToggle(ctx,strip,sites){
    let control=strip.querySelector('.active-site-toggle');
    if(!control){control=button('',()=>{},'active-site-toggle');sites.before(control)}
    sites.id='active-site-list';control.setAttribute('aria-controls',sites.id);
    const apply=()=>{const closed=strip.classList.contains('active-sites-collapsed');control.textContent=(closed?'▸':'▾')+' 진행 중인 매장 ('+groupSites(ctx.catalogue||ctx.sites).active.length+')';control.setAttribute('aria-expanded',String(!closed))};
    control.onclick=()=>{strip.classList.toggle('active-sites-collapsed');apply()};apply();
    let manage=strip.querySelector('.active-sites-manage');
    if(ctx.session?.role==='hq'){
      if(!manage){manage=button('진행 중인 매장 관리',()=>{},'active-sites-manage');sites.after(manage)}
      manage.onclick=()=>manager(ctx,undefined,true);manage.disabled=false;
    }else manage?.remove();
  }
  function mount(ctx){
    context=ctx;
    const add=document.querySelector('.site-add');if(!add)return;
    if(!document.getElementById('site-lifecycle-style')){
      const style=el('style');style.id='site-lifecycle-style';style.textContent=`
      .site-lifecycle-nav{border-top:1px solid #363636;margin-top:18px;padding-top:16px}.site-lifecycle-nav summary{cursor:pointer;color:#ccc;font-size:12px;padding:8px 10px}.site-lifecycle-nav .site{height:auto;min-height:42px}.site-lifecycle-nav p{color:#999;font-size:11px;padding:0 10px}.site-lifecycle-nav>button{display:block;width:100%;text-align:left;padding:10px;background:none;color:#aaa;border:0;font:inherit;font-size:11px;cursor:pointer}
      .site-lifecycle-dialog{background:#fff;color:#171717;border:1px solid #ddd;border-radius:12px;padding:24px;width:min(700px,calc(100vw - 32px));box-sizing:border-box;max-height:85vh;overflow:auto;font:inherit}.site-lifecycle-dialog::backdrop{background:#0007}.site-lifecycle-dialog header{display:flex;justify-content:space-between;align-items:center;gap:12px}.site-lifecycle-dialog h2{margin:0;font-size:22px}.site-lifecycle-dialog pre{white-space:pre-wrap;font:inherit;line-height:1.8;padding:14px;background:#f5f5f3}.site-lifecycle-dialog button{font:inherit;cursor:pointer;padding:9px 14px;border:1px solid #bbb;border-radius:5px;background:#fff;margin:8px 8px 8px 0}.site-lifecycle-dialog button.primary{background:#171717;color:#fff;border-color:#171717}.site-lifecycle-dialog button.danger{color:#a21d1d;border-color:#b76a6a}.site-lifecycle-dialog :disabled{opacity:.5;cursor:not-allowed}.site-lifecycle-dialog select,.site-lifecycle-dialog textarea,.site-lifecycle-dialog input{width:100%;font:inherit;padding:10px;box-sizing:border-box;margin:10px 0;border:1px solid #bbb;border-radius:4px}.site-lifecycle-dialog label{display:block;margin-top:14px;overflow-wrap:anywhere}.site-lifecycle-dialog p{line-height:1.7}.site-lifecycle-error{color:#a21d1d}.site-lifecycle-request{border-top:1px solid #ddd;margin-top:18px;padding-top:8px}
      `;document.head.append(style);
    }
    const old=document.querySelector('.site-lifecycle-nav'),open=old?.querySelector('details')?.open;
    const nav=el('section',null,'site-lifecycle-nav'),details=el('details');details.open=!!open;
    const closed=groupSites(ctx.sites).closed;nav.style.setProperty('--closed-site-rows',Math.min(closed.length,3));details.append(el('summary','종료 매장 ('+closed.length+')'));
    details.append(closedList(ctx,closed));nav.append(details);
    if(ctx.session.role==='hq')nav.append(button('종료 매장 관리',()=>manager(context)));
    else if(closed.length)nav.append(button('복구 신청·처리 상태',()=>manager(context,closed[0].code)));
    if(old)old.replaceWith(nav);else add.insertAdjacentElement('afterend',nav);
    const home=document.querySelector('.sidebar-home'),sites=document.querySelector('.side .site-list');
    if(home&&sites){
      let strip=document.querySelector('.mobile-site-strip');
      if(!strip){strip=el('div',null,'mobile-site-strip');home.before(strip);strip.append(home,sites);}
      activeSiteToggle(ctx,strip,sites);
      sites.querySelector('[data-mobile-closed-sites]')?.remove();
      const end=button('종료 매장 ('+closed.length+')',closedMenu,'mobile-closed-sites');
      end.setAttribute('data-mobile-closed-sites','');end.setAttribute('aria-haspopup','dialog');sites.append(end);
    }
  }
  const exported={groupSites,summaryText,mount};
  if(typeof module!=='undefined')module.exports=exported;else root.AlohaSiteLifecycle=exported;
})(typeof window==='undefined'?globalThis:window);
