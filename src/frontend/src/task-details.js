(() => {
  const A=window.ALOHA,U=window.DemoUI,esc=A.esc,short=at=>at?at.slice(5,16).replace('T',' ').replace('-','.'):'아직 없음';
  function status(info){
    if(info.confirmed)return {key:'confirmed',label:'완료 확인',tone:'confirmed'};
    if(info.review){const key=info.review.state==='pending'&&info.observation?'observation':info.review.state;return {key,label:key==='observation'?'AI 관측 검토':key==='pending'?'증빙 검토 대기':A.labels[key],tone:A.tone(info.review.state)};}
    if(info.extension?.state==='pending')return {key:'extension',label:'추가 기간 요청',tone:'amber'};
    return {key:info.late?'late':'planned',label:info.late?'일정 확인 필요':'계획 작업',tone:info.late?'amber':'neutral'};
  }
  function timeline(info,limit=8,brief=false){return '<ol class="task-timeline">'+info.timeline.slice(-limit).map(e=>'<li><i></i><div><time>'+short(e.at)+'</time><b>'+esc(e.label)+'</b>'+(!brief&&e.note?'<p>'+esc(e.note)+'</p>':'')+'</div></li>').join('')+'</ol>';}
  function facts(info){const t=info.task;return '<dl class="task-facts"><div><dt>계획 시작</dt><dd>'+t.start.slice(5).replace('-','.')+'</dd></div><div><dt>계획 종료</dt><dd>'+t.originalFinish.slice(5).replace('-','.')+'</dd></div>'+(info.confirmed?'<div><dt>완료일</dt><dd>'+t.actualFinish?.slice(5).replace('-','.')+'</dd></div>':'')+'<div><dt>최근 본사 검토</dt><dd>'+short(info.review?.reviewedAt||info.extension?.reviewedAt)+'</dd></div></dl>';}
  function panel(id){const info=A.taskInfo(id);if(!info)return '';const s=status(info);return '<div class="task-panel-kicker">선택한 작업 · ID '+id+'</div><div class="task-panel-heading"><h3>'+esc(info.task.name)+'</h3><span class="tag '+s.tone+'">'+s.label+'</span></div>'+facts(info)+(info.photo?'<figure class="photo panel-photo"><img src="'+esc(info.photo)+'" alt="'+esc(info.task.name)+' 시연용 증빙 사진"><figcaption>'+photoMeta(info)+'</figcaption></figure>':'<p class="no-photo">아직 연결된 증빙 사진이 없습니다.</p>')+'<section class="task-panel-history"><h4>작업·검토 이력</h4>'+timeline(info,5)+'</section>'+(info.extension?'<section class="panel-extension">'+U.extensionHTML(id)+'</section>':'');}
  const reviewFilters=[
    {key:'review',label:'확인·보완',hint:'완료 요청 · AI 관측 · 증빙 검토 · 반려',states:['request','observation','pending','rejected']},
    {key:'schedule',label:'일정·계획',hint:'계획 작업 · 일정 확인 · 추가 기간 요청',states:['planned','late','extension']},
    {key:'done',label:'처리 완료',hint:'완료 확인 · 관측 결과 수락 · 검토 수락',states:['confirmed','observed','accepted']}
  ];
  function matchesFilter(info,key){return reviewFilters.find(g=>g.key===key)?.states.some(s=>s==='extension'?info.extension?.state==='pending':status(info).key===s)||false;}
  function fieldPriority(label){return ({'현장 확인 필요':0,'보완 필요':0,'완료 확인 요청':1,'본사 검토 중':1,'진행 보고 수락':1,'보고 전':2,'AI 관측 중':3,'본사 AI 검토 중':3,'AI 관측 수락':3,'완료 확인':4})[label]??5;}
  function fieldTone(label){return label==='완료 확인'?'done':fieldPriority(label)===0?'amber':fieldPriority(label)===1?'green':fieldPriority(label)===3?'ai':'muted';}
  function sourceChip(source){
    const item=source==='observation'?['ai','AI 관측']:source==='field'?['field','현장 증빙']:['neutral','분류 미지정'];
    return '<span class="review-source-chip '+item[0]+'">'+item[1]+'</span>';
  }
  function photoMeta(info,src=info.photo){
    const sub=A.read().submissions.filter(x=>x.taskId===info.task.id&&x.photo===src).at(-1);
    const stamp=v=>v?.slice(0,16).replace('T',' ').replaceAll('-','.');
    return '<div class="photo-meta"><strong>'+esc(sub?'촬영 · 제출 '+stamp(sub.capturedAt||sub.at):'촬영 시각 미등록')+'</strong><span>'+esc(sub?.submittedBy|| (info.observation?'OxBlue 카메라':'제출자 미등록'))+'</span></div>';
  }
  window.TaskDetails={status,timeline,facts,panel,short,reviewFilters,matchesFilter,fieldPriority,fieldTone,sourceChip,photoMeta};
})();

