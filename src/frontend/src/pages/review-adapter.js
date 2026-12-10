(() => {
  const A=window.ALOHA,U=window.DemoUI,D=window.TaskDetails,$=s=>document.querySelector(s),esc=A.esc;
  const definitions=[
    ['all','전체 작업','neutral'],['request','완료 확인 요청','request'],['observation','AI 관측 검토','neutral'],
    ['extension','추가 기간 요청','amber'],['pending','증빙 검토 대기','neutral'],['rejected','반려','amber'],
    ['late','일정 확인 필요','amber'],['planned','계획 작업','neutral'],['confirmed','완료 확인','confirmed'],
    ['observed','관측 결과 수락','confirmed'],['accepted','검토 수락','confirmed']
  ];
  let scope='week',tagFilter='all',selected='39',wallView='analysis';
  document.body.classList.add('review-screen');
  const requested=new URLSearchParams(location.search).get('task');
  if(requested&&A.effectiveTasks().some(t=>t.id===requested))selected=requested;
  if(A.completed().some(t=>t.id===selected)&&!A.weekTasks(7).some(t=>t.id===selected))scope='completed';

  const picker=document.createElement('label');
  picker.className='review-week-picker';
  picker.innerHTML='<span>검토 주차</span><select id="review-week" aria-label="검토 주차">'+Array.from({length:16},(_,i)=>'<option value="'+(i+1)+'" '+(i===6?'selected':'disabled')+'>W'+(i+1)+(i===6?' · 02.17 – 02.23':' · 자료 없음')+'</option>').join('')+'</select>';
  $('.head-actions').replaceChildren(picker);

  const routes=document.createElement('section');
  routes.className='review-routes';
  routes.setAttribute('aria-label','작업 처리 상태');
  $('.summary').replaceWith(routes);
  const date=value=>value.slice(5).replace('-','.');
  const needsReview=info=>['request','pending'].includes(info.review?.state)||info.extension?.state==='pending';
  const hasStatus=(info,key)=>D.matchesFilter(info,key);
  const sourceChip=info=>D.sourceChip(info.reviewSource);
  const photo=(src,label,id='')=>{
    return `<figure class="photo"><img ${id?'id="'+id+'" ':''}src="${esc(src)}" alt="${esc(label)}"><figcaption><strong>${esc(label)}</strong>${D.photoMeta(A.taskInfo(selected),src)}</figcaption></figure>`;
  };
  function renderStatusCards(counts){
    const visible=D.reviewFilters;
    routes.innerHTML=`<div class="review-route-heading"><div><div class="review-heading-line"><h2>작업 처리 상태</h2><button type="button" class="review-all-filter" data-filter="all" aria-pressed="${tagFilter==='all'}">전체 작업 ${counts.all}건</button></div><p>확인할 상태를 선택하세요. 자료 출처는 ID 옆에 표시됩니다.</p></div><button type="button" class="secondary" data-request-history aria-haspopup="dialog">일정·작업 변경 요청</button></div>
      <div class="review-route-options" role="group" aria-label="작업 상태별 필터">
        ${visible.map(({key,label,hint})=>`<button type="button" class="review-route-card group-${key}" data-filter="${key}" aria-pressed="${tagFilter===key}" ${!counts[key]?'disabled':''}><span><strong>${label}</strong><small>${hint}</small></span><b>${counts[key]}건</b></button>`).join('')}
      </div>`;
    routes.querySelectorAll('[data-filter]').forEach(button=>button.onclick=()=>{
      tagFilter=button.dataset.filter;
      render();
      routes.querySelector('[data-filter="'+tagFilter+'"]').focus({preventScroll:true});
    });
  }
  function taskCard(info){
    const {task}=info,st=D.status(info),active=selected===task.id;
    const thumb=info.photo?`<img src="${esc(info.photo)}" alt="">`:`<span class="task-no-thumb" aria-hidden="true">${info.confirmed?'✓':'—'}</span>`;
    return `<button class="task ${active?'selected':''}" data-task="${task.id}" aria-current="${active}">
      <div class="task-body">${thumb}<div class="task-copy"><div class="task-meta"><span class="task-id">ID ${task.id}</span>${sourceChip(info)}</div><div class="task-name">${esc(task.name)}</div><div class="task-date">${date(task.start)} – ${date(task.originalFinish)}</div></div><div class="task-bottom"><span class="tag group-${D.reviewFilters.find(g=>g.states.includes(st.key))?.key||'schedule'}">${st.label}</span>${info.extension?.state==='pending'&&st.key!=='extension'?'<span class="tag group-schedule">추가 기간 요청</span>':''}</div></div>
    </button>`;
  }
  function renderQueue(rows,weekly,completed){
    const queue=$('.queue');
    const cards=tagFilter==='all'?definitions.slice(1).map(([key,label,tone])=>{
      const group=rows.filter(info=>D.status(info).key===key);
      return group.length?`<section class="task-status-group" data-status-group="${key}" aria-label="${label}">${group.map(taskCard).join('')}</section>`:'';
    }).join(''):rows.map(taskCard).join('');
    queue.innerHTML=`<div class="queue-title">${scope==='week'?'제7주 작업':'전체 완료 이력'}<span class="badge">${rows.length}</span></div>
      <div class="review-scope" role="group" aria-label="조회 범위">
        <button data-scope="week" class="${scope==='week'?'active':''}" aria-pressed="${scope==='week'}">이번 주 ${weekly.length}</button>
        <button data-scope="completed" class="${scope==='completed'?'active':''}" aria-pressed="${scope==='completed'}">완료 이력 ${completed.length}</button>
      </div>
      <div id="task-list">${cards||'<p class="review-empty">이 조건에 해당하는 작업이 없습니다.</p>'}</div>`;
    queue.querySelectorAll('[data-task]').forEach(button=>button.onclick=()=>{
      const listScroll=$('#task-list').scrollTop;
      selected=button.dataset.task;
      render();
      $('#task-list').scrollTop=listScroll;
      queue.querySelector('[data-task="'+selected+'"]').focus({preventScroll:true});
    });
    queue.querySelectorAll('[data-scope]').forEach(button=>button.onclick=()=>{
      scope=button.dataset.scope;
      tagFilter='all';
      render();
      queue.querySelector('[data-scope="'+scope+'"]').focus({preventScroll:true});
    });
  }
  function renderDetail(info){
    const detail=$('#detail');
    if(!info){detail.innerHTML='<p class="review-empty">다른 상태를 선택해 주세요.</p>';return;}
    const {task,sub,observation,review:r}=info,st=D.status(info),p=window.ALOHA_DATA.photos;
    const evidence=observation?'고정 카메라 · AI 분석 결과':sub?'현장 담당자 제출 · '+sub.attempt+'차':info.reviewSource==='observation'?'AI 관측 대상 · 분석 자료 미연결':'현장 제출 대상 · 증빙 미제출';
    let body=`<div class="detail-head"><h2>${esc(task.name)}</h2><span class="tag group-${D.reviewFilters.find(g=>g.states.includes(st.key))?.key||'schedule'}">${st.label}</span></div>
      <div class="detail-sub">ID ${selected} · 계획 ${date(task.start)} – ${date(task.originalFinish)}</div>
      <div class="review-evidence-source">${sourceChip(info)} <span>${evidence}</span></div>`;
    if(r?.reason)body+=`<section class="review-return" id="rejection-reason"><div class="review-return-head"><strong>반려 사유</strong><span>본사 · ${D.short(r.reviewedAt)}</span></div>${esc(r.reason)}</section>`;
    if(observation){
      body+='<div class="photo-tabs"><button id="analysis-view-tab" class="'+(wallView==='analysis'?'active':'')+'">원본·분석 결과</button><button id="timeline-view-tab" class="'+(wallView==='timeline'?'active':'')+'">사진 비교</button></div><div class="photo-grid analysis">'+(wallView==='analysis'?photo(p.wallAfter,'원본 · 분석 적용 전','original-photo')+photo(p.wallOverlay,'AI 분석 표시 · 같은 사진','overlay-photo'):photo(p.wallBefore,'기준 사진 · 참고','baseline-photo')+photo(p.wallAfter,'분석 예시 사진','latest-photo'))+'</div><div class="metrics"><div class="metric"><div class="metric-label">왼쪽 벽 W01 · 설치 관측률</div><div class="metric-value numeric">97.17%</div></div><div class="metric"><div class="metric-label">오른쪽 벽 W02 · 설치 관측률</div><div class="metric-value numeric">100%</div></div></div><p class="detail-note">설치 ÷ (설치 + 미설치), 인식 불가 제외 · 관측 결과 수락과 완료 확인은 구분합니다.</p>';
    }else if(selected==='40')body+='<div class="photo-grid">'+photo(p.counterBefore,'02.16 착수 전 참고')+photo(info.photo,sub?.id==='seed-40-2'?'02.19 골조 설치 완료':'최근 제출 사진')+'</div>';
    else if(info.photo)body+='<div class="photo-grid single">'+photo(info.photo,(info.confirmed?'완료 증빙':'최근 연결 사진')+(sub?' · '+sub.attempt+'차':''))+'</div>';
    else body+='<div class="review-no-photo">'+(info.confirmed?'완료 확인 이력이 있습니다. 해당 작업의 사진은 아직 연결되지 않았습니다.':'일정과 현재 이력부터 확인할 수 있습니다.')+'</div>';
    if(sub)body+='<div class="report-text"><span>현장 담당자 보고'+(sub.progressPercent!==undefined?' · 진행률 '+esc(sub.progressPercent)+'%':'')+'</span><p>'+esc(sub.report)+'</p></div>';
    body+=D.facts(info);
    if(info.extension)body+='<section class="extension-review">'+U.extensionHTML(selected)+'</section>';
    if(!info.confirmed&&['pending','request','rejected'].includes(r?.state)){
      const action=observation?'관측 결과 수락':sub?.completed?'완료 확인':'제출 내용 수락';
      body+=`<div class="actions"><span class="action-note">${observation?'카메라 원본과 분석 표시를 대조하세요.':'현장 사진과 제출 내용을 확인하세요.'}</span><div class="buttons"><button class="secondary" id="reject">반려</button><button class="${observation?'primary':'confirm-button'}" id="accept">${action}</button></div></div>`;
    }
    body+='<section class="review-history"><div class="review-history-head"><h3>최근 작업·검토 이력</h3><button class="secondary" id="all-history">전체 이력 보기 →</button></div>'+D.timeline(info,3,true)+'</section>';
    detail.innerHTML=body;
    if($('#accept'))$('#accept').onclick=()=>U.attempt(()=>{
      A.accept(selected);
      if(tagFilter!=='all')tagFilter='done';
      render();
      U.toast(observation?'관측 결과를 수락했습니다.':sub?.completed?'본사에서 완료를 확인했습니다.':'제출 내용을 수락했습니다.');
    });
    if($('#reject'))$('#reject').onclick=()=>U.reasonDialog(observation?'AI 관측 결과 반려':'증빙 반려',reason=>{
      A.reject(selected,reason);
      if(tagFilter!=='all')tagFilter='review';
      render();
    });
    if(observation){
      $('#analysis-view-tab').onclick=()=>{wallView='analysis';render();};
      $('#timeline-view-tab').onclick=()=>{wallView='timeline';render();};
    }
    U.bindExtension(detail,render);
    $('#all-history').onclick=()=>U.history(selected);
  }
  const render=()=>{
    const weekly=A.weekTasks(7),completed=A.completed();
    const baseRows=(scope==='week'?weekly:completed).map(t=>A.taskInfo(t.id));
    const counts={all:baseRows.length,...Object.fromEntries(D.reviewFilters.map(({key})=>[key,baseRows.filter(info=>hasStatus(info,key)).length]))};
    if(!counts[tagFilter])tagFilter='all';
    const rows=baseRows.filter(info=>tagFilter==='all'||hasStatus(info,tagFilter));
    if(!rows.some(info=>info.task.id===selected))selected=rows.find(needsReview)?.task.id||rows[0]?.task.id;
    renderStatusCards(counts);
    renderQueue(rows,weekly,completed);
    renderDetail(rows.find(info=>info.task.id===selected));
    U.badges();
  };
  picker.querySelector('select').onchange=()=>render();
  render();
})();
