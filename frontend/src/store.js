(() => {
  const KEY='aloha-web-demo-v1',demoNow='2025-02-20T09:00:00',clone=v=>structuredClone(v),data=window.ALOHA_DATA;
  data.photos.panels='assets/metal-panels-example.jpg';data.photos.diffuser='assets/diffuser-example.jpg';
  const examplePhotos={'16':'assets/shop-drawings-example.jpg','17':'assets/preparation-example.jpg','18':'assets/preparation-example.jpg','19':'assets/preparation-example.jpg','20':'assets/electrical-example.jpg','21':'assets/floor-finish-example.jpg','22':'assets/preparation-example.jpg','23':'assets/preparation-example.jpg','24':'assets/preparation-example.jpg','25':'assets/photo-4e7801efb79bae.jpg','26':'assets/ceiling-example.jpg','27':'assets/electrical-example.jpg','29':'assets/sprinkler-example.jpg','30':'assets/wall-inspection-example.jpg','31':'assets/ceiling-example.jpg','32':'assets/electrical-example.jpg','33':'assets/ceiling-example.jpg','34':'assets/electrical-example.jpg','35':'assets/shop-drawings-example.jpg','37':'assets/electrical-example.jpg','38':'assets/wall-inspection-example.jpg','42':'assets/sprinkler-example.jpg','43':'assets/cashwrap-board-example.jpg','44':'assets/sprinkler-example.jpg'};
  function initial(){
    const s={version:2,scenarioVersion:2,clockTick:0,sites:[],categories:{},reviews:{
      '39':{state:'request',attempt:2,reason:'일부 조명의 점등 상태가 보이지 않아 완료 여부를 확인하기 어렵습니다. 전체 조명이 켜진 상태로 다시 촬영해 주세요.',reviewedAt:'2025-02-19T16:40:00'},
      '45':{state:'pending',attempt:1,reason:''}
    },extensions:{'44':{state:'pending',original:'2025-02-21',end:'2025-02-24',reason:'스프링클러 배관 설치 후 압력 시험과 현장 점검이 남아 있습니다. 검사 기관의 방문 일정이 기존 종료일인 02.21에 맞지 않아, 02.24까지 검사와 보완 사항 확인을 마칠 수 있도록 추가 기간을 요청합니다.'}},submissions:[],events:[]};
    for(const t of data.tasks.filter(t=>t.finish<'2025-02-17'))s.reviews[t.id]={state:'confirmed',attempt:1,reason:'',actualFinish:t.finish,confirmedAt:t.finish+'T17:00:00',reviewedAt:t.finish+'T17:00:00'};
    for(const id of ['36','40','41'])s.reviews[id]={state:'confirmed',attempt:1,reason:'',actualFinish:'2025-02-19',confirmedAt:'2025-02-19T17:00:00',reviewedAt:'2025-02-19T17:00:00'};
    s.submissions=[
      {id:'seed-39-1',taskId:'39',attempt:1,at:'2025-02-19T16:30:00',photo:data.photos.lighting,report:'조명 설치 사진 제출',status:'rejected',completed:true},
      {id:'seed-39-2',taskId:'39',attempt:2,at:'2025-02-20T08:20:00',photo:data.photos.lighting,report:'전체 점등 사진을 다시 제출합니다.',status:'request',completed:true},
      {id:'seed-40-1',taskId:'40',attempt:1,at:'2025-02-16T10:00:00',photo:data.photos.counterBefore,report:'착수 전 참고 사진',status:'reference',completed:false},
      {id:'seed-40-2',taskId:'40',attempt:1,at:'2025-02-19T16:00:00',photo:data.photos.counterAfter,report:'계산대 벽체 골조 설치 완료',status:'confirmed',completed:true},
      {id:'seed-36-1',taskId:'36',attempt:1,at:'2025-02-19T15:00:00',photo:data.photos.panels,report:'금속 패널·유리 제작 및 반입 완료',status:'confirmed',completed:true},
      {id:'seed-41-1',taskId:'41',attempt:1,at:'2025-02-19T15:30:00',photo:data.photos.diffuser,report:'피팅룸 디퓨저 설치 완료',status:'confirmed',completed:true}
    ].map(x=>({...x,capturedAt:x.at,submittedBy:'현장 관리자 김현장'}));
    s.events=[{taskId:'39',action:'반려',reason:s.reviews['39'].reason,at:'2025-02-19T16:40:00'},{taskId:'45',action:'AI 관측 검토 요청',reason:'원본과 분석 표시 예시 등록',at:'2025-02-20T08:00:00'}];return s;
  }
  let state=initial();
  try{const old=JSON.parse(localStorage.getItem(KEY)||'null');if(old&&old.reviews&&old.extensions&&Array.isArray(old.submissions)&&Array.isArray(old.sites)&&Array.isArray(old.events)){
    if(old.scenarioVersion===2)state=old;
    else{const seed=initial();state={...seed,...old,version:2,scenarioVersion:2,clockTick:old.events.length,reviews:{...seed.reviews,...old.reviews},submissions:clone(old.submissions)};
      for(const [id,r] of Object.entries(seed.reviews))if(r.state==='confirmed')state.reviews[id]=clone(r);
      for(const item of seed.submissions){const existing=state.submissions.find(x=>x.id===item.id);if(existing){existing.at=item.at;if(['36','40','41'].includes(item.taskId)){existing.completed=item.completed;existing.status=item.status;}}else state.submissions.push(clone(item));}
      state.submissions.forEach((x,i)=>{if(!x.id.startsWith('seed-'))x.at='2025-02-20T09:'+String(i%60).padStart(2,'0')+':00';});
      state.events=[...seed.events,...old.events.map((e,i)=>({...e,at:'2025-02-20T09:'+String(i%60).padStart(2,'0')+':00'}))];
      for(const [id,r] of Object.entries(state.reviews)){if(r.state==='confirmed'&&!r.actualFinish){r.actualFinish='2025-02-20';r.confirmedAt='2025-02-20T09:00:00';}if(r.state==='observed')r.reviewedAt='2025-02-20T09:00:00';}
      state.reviews['39'].reviewedAt=state.reviews['39'].state==='confirmed'?state.reviews['39'].confirmedAt:['observed','accepted'].includes(state.reviews['39'].state)?'2025-02-20T09:00:00':'2025-02-19T16:40:00';
    }
  }}catch{}
  function fillSeedPhotoMetadata(s){
    for(const seed of initial().submissions){const sub=s.submissions.find(x=>x.id===seed.id&&x.photo===seed.photo);if(sub){sub.capturedAt??=seed.capturedAt;sub.submittedBy??=seed.submittedBy;}}
  }
  fillSeedPhotoMetadata(state);
  if(state.extensions['44']?.reason==='검사 일정 조율')state.extensions['44'].reason=initial().extensions['44'].reason;
  function save(next){try{localStorage.setItem(KEY,JSON.stringify(next));}catch{throw Error('브라우저 저장 공간이 부족합니다. 이번 변경은 저장하지 못했습니다. 사진 크기를 줄여 다시 시도해 주세요.');}state=next;}
  const change=action=>{
    let saved;
    try{saved=JSON.parse(localStorage.getItem(KEY)||'null');}catch{}
    const next=clone(saved?.scenarioVersion===2&&saved.extensions?saved:state);
    if(next.extensions['44']?.reason==='검사 일정 조율')next.extensions['44'].reason=initial().extensions['44'].reason;
    fillSeedPhotoMetadata(next);action(next);save(next);return clone(next);
  };
  function time(s){return new Date(Date.UTC(2025,1,20,9,(s.clockTick||0))).toISOString();}
  function event(s,id,action,reason=''){s.events.push({taskId:id,action,reason,at:time(s)});s.clockTick=(s.clockTick||0)+1;}
  const baseTask=id=>data.tasks.find(t=>t.id===String(id)),latest=(id,s=state)=>s.submissions.filter(x=>x.taskId===String(id)).at(-1);
  // shortcut: ID 45 is the only analysis fixture, replace with linked camera results when available.
  const hasObservation=(id,submission)=>String(id)==='45'&&!submission;
  const required=(v,label)=>{if(!String(v||'').trim())throw Error(label+'를 작성해 주세요.');return String(v).trim();};
  const validDate=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&
    Number.isFinite(Date.parse(value))&&new Date(value).toISOString().slice(0,10)===value;
  const extensionId=(taskId,extension)=>extension?.id||'extension:'+taskId;
  const extensionRequests=(s=state)=>[
    ...Object.entries(s.extensions).map(([taskId,e])=>({...e,taskId,id:extensionId(taskId,e)})),
    ...(s.extensionHistory||[])
  ];
  function approvedExtension(taskId,s=state){
    const current=s.extensions[taskId];
    return current?.state==='approved'?current:(s.extensionHistory||[]).find(e=>e.taskId===taskId&&e.state==='approved');
  }
  const labels={request:'완료 확인 요청',confirmed:'완료 확인',pending:'검토 대기',rejected:'반려',observed:'관측 결과 수락',accepted:'검토 수락',reference:'착수 전 참고'};
  const tone=s=>['confirmed','observed','accepted'].includes(s)?'confirmed':s==='rejected'?'amber':s==='request'?'request':'neutral';
  const effectiveTask=t=>{const r=state.reviews[t.id],plannedFinish=approvedExtension(t.id)?.end||t.finish;return {...t,originalFinish:t.finish,plannedFinish,actualFinish:r?.actualFinish||null,finish:r?.state==='confirmed'&&r.actualFinish?r.actualFinish:plannedFinish};};
  const effectiveTasks=()=>data.tasks.map(effectiveTask);
  const weekTasks=week=>{const from=Date.UTC(2025,0,6)+(week-1)*7*86400000,to=from+6*86400000;return effectiveTasks().filter(t=>Date.parse(t.actualStart||t.start)<=to&&Date.parse(t.finish)>=from);};
  function weekSubmissions(week){
    const first=Date.UTC(2025,0,6)+(week-1)*7*86400000;
    const start=new Date(first).toISOString().slice(0,10);
    const end=new Date(first+7*86400000).toISOString().slice(0,10);
    return clone(state.submissions.filter(s=>s.status!=='reference'&&s.at.slice(0,10)>=start&&s.at.slice(0,10)<end));
  }
  const counts=()=>({brea:Object.values(state.reviews).filter(r=>['request','pending'].includes(r.state)).length+Object.values(state.extensions).filter(e=>e.state==='pending').length,extensions:Object.values(state.extensions).filter(e=>e.state==='pending').length});
  const completed=()=>effectiveTasks().filter(t=>state.reviews[t.id]?.state==='confirmed');
  function reject(id,reason){reason=required(reason,'반려 사유');return change(s=>{if(!s.reviews[id])throw Error('검토할 작업을 선택해 주세요.');Object.assign(s.reviews[id],{state:'rejected',reason,reviewedAt:time(s)});const sub=latest(id,s);if(sub)sub.status='rejected';event(s,id,'반려',reason);});}
  function accept(id){return change(s=>{if(!s.reviews[id])throw Error('작업을 찾지 못했습니다.');const sub=latest(id,s),r=s.reviews[id];r.state=hasObservation(id,sub)?'observed':sub?.completed?'confirmed':'accepted';r.reviewedAt=time(s);if(r.state==='confirmed'){r.confirmedAt=time(s);r.actualFinish='2025-02-20';}if(sub)sub.status=r.state;event(s,id,labels[r.state]);});}
  function handoffUnobservable(id,{target,reason,observationId}){
    id=String(id);if(!baseTask(id))throw Error('작업을 찾지 못했습니다.');
    target=required(target,'확인 위치');reason=required(reason,'탐지 불가 사유');observationId=required(observationId,'관측 ID');
    return change(s=>{s.fieldHandoffs||={};if(s.fieldHandoffs[id]?.observationId===observationId)return;
      s.fieldHandoffs[id]={target,reason,observationId,state:'requested',at:time(s)};
      event(s,id,'현장 확인 자동 요청',target+' · '+reason);
    });
  }
  function submit(id,p){const progress=p.progressPercent===undefined?(p.completed===false?0:100):p.progressPercent;
    if(typeof progress!=='number'||!Number.isFinite(progress)||progress<0||progress>100)throw Error('진행률은 0~100 사이 숫자로 입력해 주세요.');
    p={...p,completed:progress===100};const task=baseTask(id);if(!task)throw Error('작업을 찾지 못했습니다.');if(!p.photo)throw Error('증빙 사진을 추가해 주세요.');if(!p.completed)required(p.report,'남은 작업의 사유');
    return change(s=>{
      const r=s.reviews[id]||(s.reviews[id]={state:'pending',attempt:0,reason:''}),at=time(s);
      r.attempt++;r.state=p.completed?'request':'pending';delete r.actualFinish;delete r.confirmedAt;
      s.submissions.push({id:crypto.randomUUID(),taskId:id,attempt:r.attempt,at,capturedAt:null,submittedBy:'현장 관리자 김현장',photo:p.photo,report:String(p.report||'').trim(),completed:!!p.completed,progressPercent:progress,status:r.state});
      if(p.extension){
        const previous=s.extensions[id];
        const original=approvedExtension(id,s)?.end||task.finish;
        const reason=required(p.extension.reason,'추가 기간 요청 사유');
        if(!validDate(p.extension.end)||p.extension.end<=original)throw Error('기존 종료일 이후의 요청 종료일을 선택해 주세요.');
        if(previous){
          s.extensionHistory||=[];
          s.extensionHistory.unshift({...previous,taskId:id,id:extensionId(id,previous),state:previous.state==='pending'?'superseded':previous.state});
        }
        const requestId='extension:'+crypto.randomUUID();
        s.extensions[id]={id:requestId,state:'pending',original,end:p.extension.end,reason,at};
        s.events.push({taskId:id,requestId,action:'추가 기간 요청',reason,at});
      }
      if(s.fieldHandoffs?.[id])s.fieldHandoffs[id].state='submitted';
      event(s,id,'증빙 제출',progress+'% · '+(p.report||''));
    });}
  function decideExtension(id,approved,reason='',expectedId){if(!approved)reason=required(reason,'반려 사유');return change(s=>{const request=s.extensions[id];if(request?.state!=='pending'||(expectedId&&extensionId(id,request)!==expectedId))throw Error('현재 검토 대기 중인 요청을 다시 확인해 주세요.');Object.assign(request,{state:approved?'approved':'rejected',reviewReason:reason,reviewedAt:time(s)});event(s,id,approved?'추가 기간 수락':'추가 기간 반려',reason);});}
  function validateAttachments(attachments){
    if(!Array.isArray(attachments)||attachments.length>3||attachments.some(f=>!f.name||f.name.length>200||!/^data:application\/octet-stream;base64,[A-Za-z0-9+/]*={0,2}$/.test(f.data)||f.data.length>1400000))throw Error('첨부파일을 확인해 주세요. 파일당 1MB 이하로 3개까지 가능합니다.');
  }
  function createChangeRequest(taskId,direction,kind,details,proposal={}){
    if(!baseTask(taskId)||!['hq','field'].includes(direction)||!['schedule','work'].includes(kind))throw Error('요청 정보를 확인해 주세요.');
    details=required(details,'변경 내용');
    const start=String(proposal.start||''),end=String(proposal.end||'');
    if((start&&!validDate(start))||(end&&!validDate(end))||(start&&end&&start>end))throw Error('요청 시작일과 종료일을 확인해 주세요.');
    const attachments=proposal.attachments||[];validateAttachments(attachments);
    return change(s=>{s.changeRequests||=[];const id=crypto.randomUUID(),at=time(s);s.changeRequests.push({id,taskId,direction,kind,details,reason:String(proposal.reason||'').trim(),schedule:kind==='schedule'?{start,end}:null,at,status:'pending'});if(attachments.length){s.requestMessages||={};s.requestMessages[id]=[{actor:direction,body:'요청 첨부파일',attachments,at}];}s.clockTick=(s.clockTick||0)+1;});
  }
  function addRequestMessage(id,actor,body,attachments=[]){
    body=String(body||'').trim();
    validateAttachments(attachments);
    if(!['hq','field'].includes(actor)||(!body&&!attachments.length))throw Error('메시지 또는 파일을 확인해 주세요.');
    return change(s=>{const exists=id.startsWith('extension:')?extensionRequests(s).some(r=>r.id===id):(s.changeRequests||[]).some(r=>r.id===id);if(!exists)throw Error('요청을 찾을 수 없습니다.');s.requestMessages||={};s.requestMessages[id]||=[];s.requestMessages[id].push({actor,body,attachments,at:time(s)});s.clockTick=(s.clockTick||0)+1;});
  }
  function decideChangeRequest(id,actor,approved,reason){
    reason=String(reason||'').trim();if(!approved)required(reason,'반려 사유');
    return change(s=>{const request=(s.changeRequests||[]).find(r=>r.id===id);if(!request||request.status!=='pending'||request.direction===actor||!['hq','field'].includes(actor))throw Error('처리할 수 없는 요청입니다.');Object.assign(request,{status:approved?'approved':'rejected',response:reason,respondedAt:time(s)});s.clockTick=(s.clockTick||0)+1;});
  }
  function addSite(site){required(site.name,'매장명');required(site.country,'국가');required(site.city,'도시');if(!Number.isFinite(site.lat)||!Number.isFinite(site.lon)||Math.abs(site.lat)>90||Math.abs(site.lon)>180)throw Error('유효한 지도 위치를 선택해 주세요.');if(site.oxblue){let url;try{url=new URL(site.oxblue);}catch{throw Error('올바른 카메라 링크를 입력해 주세요.');}if(!['http:','https:'].includes(url.protocol))throw Error('웹 주소 형식의 카메라 링크를 입력해 주세요.');}const item={...site,id:'new-'+crypto.randomUUID(),count:0};change(s=>s.sites.push(item));return item;}
  const reset=()=>{localStorage.removeItem(KEY);state=initial();};
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const categories={WALL:'벽',FLOOR:'바닥',CEILING:'천장',FIXTURE:'집기·조명',MEP:'설비',ADMIN:'검사·행정',OTHER:'기타'};
  const classifiedSource=value=>['WALL','FLOOR','CEILING'].includes(value)?'observation':'field';
  function category(t){if(state.categories?.[t.id])return state.categories[t.id];if(['36','39','40','41','50','54'].includes(t.id))return 'FIXTURE';if(/검사|승인|inspection|permit|approval/i.test(t.name))return 'ADMIN';if(/전기|스프링클러|배관|electrical|sprinkler|plumb|hvac|MEP/i.test(t.name))return 'MEP';if(/ceiling|천장/i.test(t.name))return 'CEILING';if(/바닥|floor|concrete|slab/i.test(t.name))return 'FLOOR';if(/wall|drywall|벽|골조/i.test(t.name))return 'WALL';return 'OTHER';}
  function classify(id,value){if(!baseTask(id)||!categories[value])throw Error('작업과 분류를 확인해 주세요.');change(s=>{s.categories||={};s.categories[id]=value;});}
  function taskInfo(id){const base=baseTask(id);if(!base)return null;const task=effectiveTask(base),review=state.reviews[id],sub=latest(id),extension=state.extensions[id],confirmed=review?.state==='confirmed';const timeline=[{at:(task.actualStart||task.start)+'T09:00:00',label:task.actualStart?'현장 착수':'계획 시작',note:''}];
    for(const x of state.submissions.filter(x=>x.taskId===id))timeline.push({at:x.at,label:x.status==='reference'?'착수 전 참고 사진':x.attempt+'차 사진 제출',note:x.report});
    for(const e of state.events.filter(e=>e.taskId===id))timeline.push({at:e.at,label:e.action,note:e.reason});
    if(review?.confirmedAt&&!timeline.some(e=>e.label==='완료 확인'&&e.at===review.confirmedAt))timeline.push({at:review.confirmedAt,label:'본사 완료 확인',note:'사진·작업 내용 확인'});
    if(review?.reviewedAt&&['observed','accepted'].includes(review.state)&&!timeline.some(e=>e.at===review.reviewedAt))timeline.push({at:review.reviewedAt,label:labels[review.state],note:''});
    const observation=hasObservation(id,sub);
    const reviewSource=sub?'field':observation?'observation':classifiedSource(category(task));
    timeline.sort((a,b)=>a.at.localeCompare(b.at));return {task,review:clone(review||null),sub:clone(sub||null),extension:clone(extension||null),confirmed,late:!confirmed&&task.finish<'2025-02-20',observation,reviewSource,photo:sub?.photo||(observation?data.photos.wallAfter:examplePhotos[id]||null),examplePhoto:!sub&&!observation&&!!examplePhotos[id],timeline};
  }
  window.ALOHA={read:()=>clone(state),latest:id=>clone(latest(id)||null),counts,effectiveTasks,weekTasks,weekSubmissions,completed,taskInfo,demoNow,reject,accept,submit,handoffUnobservable,decideExtension,extensionRequests:()=>clone(extensionRequests()),extensionId,createChangeRequest,decideChangeRequest,addRequestMessage,addSite,reset,labels,tone,esc,categories,category,classifiedSource,classify};
})();
