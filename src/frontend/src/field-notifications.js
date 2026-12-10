/* Field notifications: projection, bell, history and scoped asynchronous reads. */
((root)=>{
  'use strict';
  function notificationRecords(tasks,histories){
    const seen=new Set(),rows=[];
    for(const task of tasks)for(const event of histories.get(task.id)||[]){
      if(event.event_type!=='review_reject'||seen.has(String(event.id)))continue;
      seen.add(String(event.id));rows.push({id:event.id,task_id:task.id,task_name:task.task_name,source_task_id:task.source_task_id,body:event.body||'본사 보완 요청',occurred_at:event.occurred_at});
    }
    return rows;
  }
  function rejectionNotifications(tasks){
    return tasks.filter(task=>task.status==='rejected').map(task=>{
      const review=task.latest_rejection||(task.latest_review?.event_type==='review_reject'?task.latest_review:null);
      return {id:review?.id||task.id+':rejected',task_id:task.id,task_name:task.task_name,source_task_id:task.source_task_id,
        body:review?.body||'본사에서 보완을 요청했습니다. 검토 이력을 확인하고 다시 제출해 주세요.',occurred_at:review?.occurred_at||null,carryover:!!task.field_carryover};
    });
  }
  function create({ui:U,escape:esc,formatDate:evidenceDate,history,checkSession:checkHomeSession,onTask:openTask,onAccessDenied}){
    const $=selector=>document.querySelector(selector),seenRejections=new Set();
    let api,site,schedule,home,generation=0,scope=null,notificationTasks=[],reportNotice=null,reportNoticeHistory=[],notificationDialog=null,paintNotificationDialog=null,reportFeedbackRequest=0;
  const notificationText=(ko,en)=>(document.documentElement.lang||'ko').startsWith('en')?en:ko;
  const pendingNotices=()=>[...rejectionNotifications(notificationTasks),...(reportNotice?[reportNotice]:[])];
  function renderNotifications(notify){
    $('#field-notifications')?.remove();$('#field-report-feedback')?.remove();
    const heading=$('.field-title h1');if(!heading||!home)return;
    let line=heading.closest('.field-title-line');
    if(!line){line=document.createElement('div');line.className='field-title-line';heading.before(line);line.append(heading);}
    let bell=$('#field-notification-bell');
    if(!bell){bell=document.createElement('button');bell.id='field-notification-bell';bell.type='button';bell.className='field-notification-bell';bell.dataset.noTranslate='true';bell.innerHTML='<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></svg><span></span>';line.append(bell);bell.onclick=openNotifications;}
    const notices=pendingNotices(),added=notices.filter(n=>!seenRejections.has(n.id));notices.forEach(n=>seenRejections.add(n.id));
    bell.querySelector('span').textContent=notices.length;bell.classList.toggle('has-notices',notices.length>0);bell.setAttribute('aria-label',notificationText('본사 알림 · 진행 중 '+notices.length+'건','HQ notifications · '+notices.length+' pending'));bell.title=notificationText('본사 알림과 기록','HQ notifications and history');
    if(notify&&added.length)U.toast(notificationText('새 본사 알림 '+added.length+'건','New HQ notifications: '+added.length));
    paintNotificationDialog?.();
  }
  const languageChanged=()=>{if(home)renderNotifications(false);};
  document.addEventListener('aloha:language-changed',languageChanged);
  function openNotifications(){
    if(!home)return;
    const current=generation,code=site.code,scheduleId=schedule,tasks=notificationTasks.slice();let lane='active',alive=true,loading=false,records=null,failure='';
    const dialog=U.dialog(notificationText('본사 알림','HQ notifications'),'<div class="field-alert-center" data-no-translate="true"></div>',{onClose:()=>{alive=false;paintNotificationDialog=null;notificationDialog=null;}});
    notificationDialog=dialog;const box=dialog.el.querySelector('.field-alert-center'),active=()=>alive&&dialog.el.isConnected&&current===generation&&site?.code===code&&schedule===scheduleId;
    const paint=()=>{
      if(!active())return;
      dialog.el.querySelector('header h2').textContent=notificationText('본사 알림','HQ notifications');
      const pending=pendingNotices(),ids=new Set(pending.map(n=>String(n.id)));
      const all=records?[...records,...reportNoticeHistory]:null;
      const rows=lane==='active'?pending:all?.filter(n=>lane==='history'||!ids.has(String(n.id)));
      box.innerHTML='<div class="field-alert-tabs" role="tablist">'+[['active',notificationText('진행 중','Pending')+' '+pending.length],['done',notificationText('처리 완료','Handled')],['history',notificationText('전체 기록','All history')]].map(([key,label])=>'<button type="button" role="tab" aria-selected="'+(lane===key)+'" data-alert-lane="'+key+'">'+label+'</button>').join('')+'</div>'
        +'<p class="field-alert-hint">'+notificationText('반려·보완 요청 기록입니다. 처리 완료는 보완 제출 등으로 알림 대기가 해제된 상태이며 작업 완료 확인과는 다릅니다. 보고서 기록은 조회 주차 기준입니다.','Rejection and correction history. Handled means the notification is no longer pending; it does not confirm task completion.')+'</p>'
        +(lane!=='active'&&!records?'<p role="status">'+esc(failure||notificationText('기록을 불러오는 중…','Loading history…'))+'</p>'+(failure?'<button type="button" data-alert-retry>'+notificationText('다시 시도','Retry')+'</button>':''):'<div class="field-alert-records">'+(rows?.length?rows.slice().sort((a,b)=>String(b.occurred_at||'').localeCompare(String(a.occurred_at||''))).map(n=>'<button type="button" class="field-alert-record" data-alert-id="'+esc(n.id)+'"><span class="field-alert-record-head"><strong>'+esc((n.source_task_id?'ID '+n.source_task_id+' · ':'')+n.task_name)+'</strong><small>'+ (ids.has(String(n.id))?notificationText('진행 중','Pending'):notificationText('처리 완료','Handled'))+'</small></span><span>'+esc(n.body)+'</span><time>'+esc(n.occurred_at?evidenceDate(n.occurred_at):'—')+'</time></button>').join(''):'<p class="field-note">'+notificationText('해당 알림이 없습니다.','No notifications in this view.')+'</p>')+'</div>');
      box.querySelectorAll('[data-alert-lane]').forEach(button=>button.onclick=()=>{lane=button.dataset.alertLane;paint();if(lane!=='active'&&!records&&!loading)load();});
      box.querySelector('[data-alert-retry]')?.addEventListener('click',load);
      box.querySelectorAll('[data-alert-id]').forEach(button=>button.onclick=()=>{const n=(lane==='active'?pending:all).find(n=>String(n.id)===button.dataset.alertId);if(n?.task_id){dialog.close();openTask(n.task_id);}else if(n){U.dialog(notificationText('보고서 반려 기록','Report rejection'),'<p class="field-note">'+esc(n.task_name)+'</p><p class="field-alert-body">'+esc(n.body)+'</p><time>'+esc(n.occurred_at?evidenceDate(n.occurred_at):'—')+'</time>');}});
    };
    async function load(){
      if(loading||!active())return;loading=true;failure='';paint();
      try{
        await checkHomeSession();if(!active())return;
        let index=0,failed=false;const histories=new Map(),scanActive=()=>active()&&!failed;
        await Promise.all(Array.from({length:Math.min(3,tasks.length)},async()=>{while(scanActive()&&index<tasks.length){const task=tasks[index++],data=await history(api,code,scheduleId,task.id,{active:scanActive});if(!active())return;if(data)histories.set(task.id,data.items);}})).catch(error=>{failed=true;throw error;});
        if(!active())return;records=notificationRecords(tasks,histories);
      }catch(error){if(active()&&(error.status===401||error.status===403)){reset();onAccessDenied(error,notificationText('로그인 계정 또는 조회 권한이 변경되었습니다. 다시 로그인해 주세요.','Your account or access changed. Sign in again.'));return;}if(active()){failure=error.status===401||error.status===403?notificationText('조회 권한을 다시 확인해 주세요.','Check your access and sign in again.'):notificationText('기록을 불러오지 못했습니다. 다시 시도해 주세요.','Could not load history. Please retry.');}}
      finally{loading=false;paint();}
    }
    paintNotificationDialog=paint;paint();
  }

  async function loadReportFeedback(){
    if(site?.role!=='field'||!home)return;
    const request=++reportFeedbackRequest,current=generation,code=site.code,scheduleId=schedule,start=home.period_start;
    const active=()=>request===reportFeedbackRequest&&current===generation&&site?.role==='field'&&site.code===code&&schedule===scheduleId&&home?.period_start===start;
    try{
      const query=new URLSearchParams({week_start:start,limit:'20'});
      const data=await api.request(api.schedule(code,scheduleId)+'/reports?'+query);
      if(!active())return;
      const latest=data.items.filter(row=>row.schedule_id===scheduleId&&row.period_start===start)
        .sort((a,b)=>b.revision-a.revision)[0];
      reportNoticeHistory=data.items.filter(row=>row.schedule_id===scheduleId&&row.period_start===start&&row.decision_outcome==='reject').map(row=>({id:'report:'+row.id,task_name:'주간 보고서 · '+row.period_start+' · 개정 '+row.revision,body:row.decision_reason||'기록된 반려 사유가 없습니다.',occurred_at:row.decided_at}));
      reportNotice=latest?.decision_outcome==='reject'?reportNoticeHistory.find(row=>row.id==='report:'+latest.id):null;
      renderNotifications(false);
    }catch(error){
      if(active()&&(error.status===401||error.status===403)){reportNotice=null;reportNoticeHistory=[];notificationDialog?.close();renderNotifications(false);}
    }
  }
    function reset(){generation++;reportFeedbackRequest++;notificationDialog?.close();notificationDialog=null;paintNotificationDialog=null;home=null;notificationTasks=[];reportNotice=null;reportNoticeHistory=[];$('#field-notification-bell')?.remove();}
    function update(next,notify=false){
      if(!scope||scope.api!==next.api||scope.site!==next.site?.code||scope.schedule!==next.schedule||scope.generation!==next.generation||scope.period!==next.home?.period_start){reset();scope={api:next.api,site:next.site?.code,schedule:next.schedule,generation:next.generation,period:next.home?.period_start};}
      ({api,site,schedule,home}=next);notificationTasks=next.tasks||[];renderNotifications(notify);
    }
    return {update,reset,loadReports:loadReportFeedback,destroy(){reset();document.removeEventListener('aloha:language-changed',languageChanged);}};
  }
  const api={create,notificationRecords,rejectionNotifications};
  if(typeof module!=='undefined')module.exports=api;else root.FieldNotifications=api;
})(typeof window==='undefined'?globalThis:window);
