/* Preserve the delivered widget. Add stored turns and contextual follow-up questions. */
(function initChat() {
  if(!['aws','api'].includes(new URLSearchParams(location.search).get('mode')))return;
  const $=s=>document.querySelector(s),widget=$('#chat-widget'),launcher=$('#chat-launcher');
  if(!widget||!launcher)return;
  let role;
  try{role=JSON.parse(document.getElementById('aloha-session-bootstrap')?.textContent||'null')?.session?.role;}catch{}
  role=role||window.AWSConnection?.role;
  if((role||window.AWSChatContext?.()?.role)==='field'){widget.remove();launcher.remove();return;}
  if(role!=='hq'){window.addEventListener('aloha:context-changed',initChat,{once:true});return;}
  const M=QwenChatModel,input=$('#chat-input'),answer=$('#chat-answer'),question=$('#chat-question');
  const historyBox=document.createElement('div');historyBox.className='chat-history';question.before(historyBox);
  const more=document.createElement('button');more.type='button';more.className='chat-history-more';more.textContent='이전 대화 더 보기';historyBox.before(more);
  const questionTime=document.createElement('div'),answerTime=document.createElement('div');
  questionTime.className=answerTime.className='chat-turn-time';question.after(questionTime);answer.after(answerTime);
  let generation=0,lastKey='',turns=[],nextBefore=null,busy=false,lastAttempt=null,sourceDialog=null;
  const context=()=>window.AWSChatContext?.();
  const key=c=>M.scopeKey(c)+'|'+!!c?.ready+'|'+c?.connected;
  const defaults=c=>c?.sourceOnly?['보관된 사진과 JSON은 몇 개인가요?','사진은 언제부터 언제까지 있나요?']:['이번 주 작업 진행 상태를 요약해줘','이번 주 확인이 필요한 작업은?'];
  function suggestions(values){
    document.querySelectorAll('[data-chat-question]').forEach((b,i)=>{b.textContent=values[i]||'';b.dataset.chatQuestion=values[i]||'';b.disabled=busy||!values[i];b.style.display=values[i]?'':'none';});
  }
  function setBusy(value){busy=value;input.disabled=value;$('.chat-send').disabled=value;more.disabled=value;document.querySelectorAll('[data-chat-question]').forEach(b=>b.disabled=value||!b.dataset.chatQuestion);}
  function describe(c){
    const name=c?.name||c?.site?.name||'매장 연결 확인 중';
    $('.chat-head small').textContent=name+' · 프로젝트 도우미';
    $('.chat-context').replaceChildren();const b=document.createElement('b');b.textContent='현재 확인 범위';$('.chat-context').append(b,document.createTextNode(name+(c?.sourceOnly?' · AWS 원본 사진·영역 분석 JSON':(c?.week?' · 제'+c.week+'주':'')+' · 일정 · 관측 · 현장 제출 · 검토 상태')));
    $('.chat-disclaimer').textContent='대화는 현재 계정·매장·주차별로 저장됩니다.';
  }
  function stamp(value){if(!value)return '';try{return new Intl.DateTimeFormat('ko-KR',{dateStyle:'short',timeStyle:'short',timeZone:context()?.site?.timezone||'Asia/Seoul'}).format(new Date(value));}catch{return '';}}
  function retryButton(turn){
    const retry=document.createElement('button');retry.type='button';retry.className='chat-retry';retry.textContent='다시 시도';retry.onclick=()=>ask(turn.question,turn.request_id);$('.chat-links').append(retry);
  }
  function sourceLabel(record) {
    const types = {
      submission_rejection:'반려 기록', manager_submission:'현장 제출', ai_observation:'AI 관측',
      weekly_schedule:'주간 공정표', task_schedule:'작업 일정', change_request:'변경 요청', report_readiness:'보고서 준비 상태', report_pdf:'저장된 주간 보고서',
    };
    const scheduleScope = {starting:'시작 예정 작업', continuing:'이전 주차에서 이어지는 작업'};
    const label = record.type === 'weekly_schedule' ? scheduleScope[record.scope] || types[record.type] : types[record.type];
    return [label, record.task_name, record.target, record.date || record.week_start].filter(Boolean).join(' · ');
  }
  function sourceFields(items) {
    return '<dl class="chat-source-fields">' + items.map(([label, value]) =>
      '<div><dt>' + M.esc(label) + '</dt><dd>' + M.esc(value ?? '—') + '</dd></div>').join('') + '</dl>';
  }
  function sourceTable(headers, rows, empty) {
    if (!rows.length) return '<p>' + M.esc(empty) + '</p>';
    return '<div class="chat-source-table"><table><thead><tr>' + headers.map(h => '<th scope="col">' + M.esc(h) + '</th>').join('') +
      '</tr></thead><tbody>' + rows.map(row => '<tr>' +
        row.map(value => '<td>' + M.esc(value ?? '—') + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>';
  }
  async function sourceContent(record, ctx) {
    const {site_code: site, schedule_id: schedule, task_id: task, record_id: id, week_start: week} = record;
    if (record.type === 'report_pdf') {
      return {body: sourceFields([['보고 주차 시작', week], ['보고서 버전', record.revision]]), pdf: await ctx.api.file(site, id)};
    }
    if (record.type === 'weekly_schedule') {
      const {items} = await ctx.api.tasks(site, schedule, week);
      const finish = new Date(Date.parse(week) + 6 * 86400000).toISOString().slice(0,10);
      const statusGroups = {
        confirmed:['confirmed'], needs_review:['review_pending','completion_requested','observation_review_pending'],
        needs_evidence:['planned','ai_observing','field_confirmation_required','rejected'], rejected:['rejected'],
      };
      const rows = items.filter(t => {
        const statuses = statusGroups[record.status_filter];
        if (statuses && !statuses.includes(t.status)) return false;
        if (record.scope === 'starting') return t.planned_start && week <= t.planned_start && t.planned_start <= finish;
        if (record.scope === 'continuing') return t.planned_start && t.planned_start < week;
        return true;
      });
      return {body: sourceTable(['ID', '작업', '예정 시작', '예정 종료'], rows.map(t =>
        [t.source_task_id, t.task_name, t.planned_start, t.planned_finish]), '이 주차에 예정된 작업이 없습니다.')};
    }
    if (record.type === 'task_schedule') {
      const t = await ctx.api.taskDetail(site, schedule, task, week);
      return {body: sourceFields([['작업 ID', t.source_task_id], ['원래 시작', t.start], ['원래 종료', t.finish],
        ['적용 시작', t.planned_start], ['적용 종료', t.planned_finish]])};
    }
    if (record.type === 'change_request') {
      const data = await ctx.api.requestDetail(site, schedule, id);
      const status = {pending:'승인 대기', accepted:'승인', rejected:'반려', applied:'적용 완료'};
      return {body: sourceFields([['작업 ID', data.source_task_id], ['요청 상태', status[data.status] || data.status],
        ['요청 시작일', data.proposed_start], ['요청 종료일', data.proposed_finish],
        ['변경할 작업', data.proposed_work], ['요청 사유', data.reason]])};
    }
    if (record.type === 'report_readiness') {
      const data = await ctx.api.reportInput(site, schedule, week);
      const tasks = data.readiness.tasks.filter(t => !t.has_data);
      return {body: sourceFields([['보고 기간', data.period_start + ' ~ ' + data.period_end],
        ['생성 가능 여부', data.ready_for_final ? '최종 보고서 생성 가능' : '최종 보고서 자료 확인 필요'],
        ['비전 자료', data.readiness.vision.complete ? '확인 완료' : '전달 대기']]) +
        sourceTable(['작업', '필요 자료'], tasks.map(t => [t.task_name, t.needs_manager_photo ? '현장 사진' : '증빙 자료']),
          '자료가 빠진 작업이 없습니다.')};
    }
    const rejection = record.type === 'submission_rejection';
    const data = rejection ? await ctx.api.rejectionRecord(site, schedule, task, record.review_id) :
      await ctx.api.taskSource(site, schedule, task, record.type, id);
    if (data.site_code !== site || data.schedule_id !== schedule || data.task_id !== task ||
        (rejection ? data.review_id !== record.review_id : data.record_id !== id)) {
      throw Error('이 답변에 연결된 원본을 확인할 수 없습니다.');
    }
    if (record.type === 'ai_observation') {
      const o = data.observation;
      return {body: sourceFields([['작업 ID', data.source_task_id], ['관측일', o.date], ['영역', o.target],
        ['시야', o.view], ['설치율', o.installed_percent == null ? '관측 수치 없음' : o.installed_percent + '%'],
        ...(o.hold_reason ? [['관측 불가 사유', o.hold_reason]] : [])]), photos: o.photo_ids, photoTitle: '관측 사진'};
    }
    const sub = data.submission;
    const attempt = Number.isInteger(sub.attempt) ? sub.attempt + '차 제출' : '현장 제출';
    const body = rejection ?
      '<div class="chat-source-meta">ID ' + M.esc(data.source_task_id) + ' · ' + M.esc(attempt) +
      '</div><div class="chat-source-reason"><strong>반려 사유</strong><time>' + M.esc(stamp(data.reviewed_at)) +
      '</time><p>' + M.esc(data.reason || '등록된 반려 사유가 없습니다.') + '</p></div>' :
      sourceFields([['작업 ID', data.source_task_id], ['제출 차수', attempt],
        ['진행률', sub.progress_percent == null ? '—' : sub.progress_percent + '%'],
        ['현장 보고', sub.description]]);
    return {body, photos: sub.photo_ids, photoTitle: rejection ? '반려된 제출 사진' : '제출 사진',
      capture: sub.captured_at, photoAlt: attempt};
  }
  function openSources(records, ctx) {
    const photoUrls = [];
    const photoLoader = ProjectPhotoLoader.create({api: ctx.api});
    let selection = 0;
    const picker = records.length > 1 ? '<label class="chat-source-picker">근거 자료<select>' +
      records.map((record, index) => '<option value="' + index + '">' + M.esc(sourceLabel(record)) + '</option>').join('') +
      '</select></label>' : '';
    const dialog = DemoUI.dialog('원본 보기', picker + '<div class="chat-source-content"></div>', {
        wide: true,
        onClose: () => {
          selection++;
          photoLoader.dispose();
          photoUrls.splice(0).forEach(url => URL.revokeObjectURL(url));
          sourceDialog = null;
        },
      });
    sourceDialog = dialog;
    dialog.el.classList.add('chat-source-modal');
    const content = dialog.el.querySelector('.chat-source-content');
    async function show(record) {
      const request = ++selection;
      const scope = 'chat-source-' + request;
      photoLoader.reset(scope);
      content.innerHTML = '<p role="status">원본 자료를 불러오는 중…</p>';
      photoUrls.splice(0).forEach(url => URL.revokeObjectURL(url));
      try {
        const data = await sourceContent(record, ctx);
        if (!content.isConnected || request !== selection) return;
        content.innerHTML = '<h3 class="chat-source-title">' + M.esc(sourceLabel(record)) + '</h3>' + data.body;
        if (data.pdf) {
          const url = URL.createObjectURL(data.pdf);
          photoUrls.push(url);
          const link = document.createElement('a');
          link.href = url;
          link.target = '_blank';
          link.rel = 'noopener';
          link.textContent = '저장된 PDF 열기';
          content.append(link);
          const download = document.createElement('a');
          download.href = url;
          download.download = 'Weekly-report-' + record.week_start + '-r' + record.revision + '.pdf';
          download.textContent = 'PDF 다운로드';
          download.style.marginLeft = '16px';
          content.append(download);
        }
        if (!data.photos) return;
        content.insertAdjacentHTML('beforeend', '<div class="chat-source-photo-head"><h3>' + M.esc(data.photoTitle) + '</h3>' +
          (data.capture ? '<small>촬영 · ' + M.esc(stamp(data.capture)) + '</small>' : '') +
          '</div><div class="chat-source-photos"></div>');
        const photos = content.querySelector('.chat-source-photos');
        if (!data.photos.length) photos.textContent = '볼 수 있는 사진이 없습니다.';
        for (const [index, id] of data.photos.entries()) {
          const item = document.createElement('figure');
          const img = document.createElement('img');
          img.alt = (data.photoAlt || data.photoTitle) + ' ' + (index + 1);
          const status = document.createElement('figcaption');
          status.setAttribute('role', 'status');
          status.textContent = '미리보기를 불러오는 중…';
          const original = document.createElement('button');
          original.type = 'button';
          original.textContent = '원본 사진 보기';
          original.setAttribute('aria-label', img.alt + ' 원본 사진 보기');
          img.addEventListener('load', () => { if (!original.disabled) status.textContent = ''; });
          img.addEventListener('error', () => { status.textContent = '사진을 불러오지 못했습니다.'; });
          item.append(img, original, status);
          photos.append(item);
          const unbind = photoLoader.bind(img, {site: record.site_code, id, scope});
          original.onclick = async () => {
            original.disabled = true;
            item.setAttribute('aria-busy', 'true');
            status.textContent = '원본 사진을 불러오는 중…';
            try {
              const url = await photoLoader.url(record.site_code, id, {original: true});
              if (!item.isConnected || request !== selection) return;
              unbind();
              img.loading = 'eager';
              img.src = url;
              img.style.width = '100%';
              img.style.maxHeight = 'none';
              img.style.objectFit = 'contain';
              item.style.gridColumn = '1 / -1';
              original.textContent = '원본 사진 표시 중';
              status.textContent = '원본 사진';
            } catch (error) {
              if (item.isConnected && request === selection && error.name !== 'AbortError') {
                status.textContent = '원본 사진을 불러오지 못했습니다.';
                original.disabled = false;
              }
            } finally {
              if (item.isConnected && request === selection) item.removeAttribute('aria-busy');
            }
          };
        }
      } catch (error) {
        if (content.isConnected && request === selection) {
          content.innerHTML = '<p role="alert">' + M.esc(error.message || '원본 자료를 불러오지 못했습니다.') + '</p>';
        }
      }
    }
    const select = dialog.el.querySelector('.chat-source-picker select');
    if (select) select.onchange = () => show(records[Number(select.value)]);
    show(records[0]);
  }
  function render(){
    const ctx=context();
    describe(ctx);more.style.display=nextBefore?'':'none';$('.chat-links').replaceChildren();
    historyBox.innerHTML=turns.slice(0,-1).map(t=>'<section class="chat-stored-turn"><div class="chat-user">'+M.esc(t.question)+'</div><div class="chat-turn-time">'+M.esc(stamp(t.asked_at))+'</div><div class="chat-label">ALOHA AI · Qwen</div><div class="chat-answer">'+M.format(t,ctx)+'</div><div class="chat-turn-time">'+M.esc(stamp(t.answered_at))+'</div></section>').join('');
    const latest=turns.at(-1);
    questionTime.textContent=stamp(latest?.asked_at);answerTime.textContent=stamp(latest?.answered_at);
    if(latest){question.textContent=latest.question;answer.innerHTML=M.format(latest,ctx);answer.dataset.state=latest.status==='complete'?'ready':'error';suggestions(latest.status==='complete'&&latest.suggestions?.length===2?latest.suggestions:defaults(ctx));if(latest.status!=='complete')retryButton(latest);}
    else{question.textContent='현재 현장에 대해 질문하세요.';answer.textContent=context()?.connected===false?(context().reason||'이 매장의 자료가 아직 연결되지 않았습니다.'):'이번 주 작업이나 확인이 필요한 내용을 질문해 주세요.';answer.dataset.state='idle';suggestions(defaults(context()));}
  }
  function idle(){generation++;turns=[];nextBefore=null;lastAttempt=null;setBusy(false);answer.removeAttribute('aria-busy');render();}
  async function restore(older=false){
    const c=context();if(!M.available(c)||busy)return;
    const snapshot=key(c),request=++generation;setBusy(true);answer.setAttribute('aria-busy','true');
    try{
      const result=await M.history(c,{before:older?nextBefore:null,isCurrent:()=>request===generation&&snapshot===key(context())});
      if(request!==generation)return;
      turns=older?[...result.turns,...turns]:result.turns;nextBefore=result.next_before;render();
      if(!older)$('.chat-messages').scrollTop=$('.chat-messages').scrollHeight;
    }catch(e){if(request===generation){answer.textContent='대화 내역을 불러오지 못했습니다. '+e.message;answer.dataset.state='error';}}
    finally{if(request===generation){setBusy(false);answer.removeAttribute('aria-busy');}}
  }
  async function ask(text,requestId){
    const q=text.trim();if(!q||busy)return;
    const c=context(),snapshot=key(c),request=++generation;
    const id=requestId||crypto.randomUUID();lastAttempt={question:q,request_id:id};setBusy(true);describe(c);
    turns=turns.filter(t=>t.request_id!==id);turns.push({request_id:id,question:q,status:'pending',asked_at:new Date().toISOString()});render();
    answer.textContent='저장된 자료를 확인하는 중…';answer.setAttribute('aria-busy','true');answer.dataset.state='loading';$('.chat-links').replaceChildren();input.value='';
    $('.chat-messages').scrollTop=$('.chat-messages').scrollHeight;
    try{
      const result=await M.answer(c,q,{requestId:id,isCurrent:()=>request===generation&&snapshot===key(context()),onPreparing:text=>{if(request===generation)answer.textContent=text;}});
      if(request!==generation)return;
      turns[turns.length-1]=result;render();
    }catch(e){if(request!==generation)return;turns[turns.length-1]={...turns.at(-1),status:'failed',error:e.message||'답변을 받지 못했습니다.'};render();}
    finally{if(request===generation){setBusy(false);answer.removeAttribute('aria-busy');$('.chat-messages').scrollTop=$('.chat-messages').scrollHeight;input.focus();}}
  }
  function close(){widget.hidden=true;launcher.hidden=false;launcher.setAttribute('aria-expanded','false');launcher.focus();}
  widget.hidden=true;launcher.hidden=false;launcher.setAttribute('aria-controls','chat-widget');launcher.setAttribute('aria-expanded','false');
  answer.setAttribute('aria-live','polite');answer.setAttribute('role','status');
  launcher.onclick=()=>{widget.hidden=false;launcher.hidden=true;launcher.setAttribute('aria-expanded','true');describe(context());restore();input.focus();};
  $('#chat-close').onclick=close;$('#chat-form').onsubmit=e=>{e.preventDefault();ask(input.value);};
  document.querySelectorAll('[data-chat-question]').forEach(b=>b.onclick=()=>ask(b.dataset.chatQuestion));
  more.onclick=()=>restore(true);$('.chat-label').textContent='ALOHA AI · Qwen';$('.chat-disclaimer').hidden=false;
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!widget.hidden&&!sourceDialog){e.stopPropagation();close();}});
  window.addEventListener('aloha:context-changed',()=>{if(lastKey!==key(context())){lastKey=key(context());sourceDialog?.close();idle();if(!widget.hidden)restore();}});
  $('.chat-messages').addEventListener('click',e=>{
    const button=e.target.closest('[data-source-turn]');
    if(button){
      const ctx=context();
      const turn=turns.find(item=>item.request_id===button.dataset.sourceTurn);
      const records=turn?M.sourceRecords(turn,ctx):[];
      if(records.length)openSources(records,ctx);
      return;
    }
    const a=e.target.closest('a');if(!a)return;const c=context(),url=new URL(a.href);
    if(c?.role==='field'&&c.openTask&&url.pathname.endsWith('02-field-submission.html')){e.preventDefault();close();c.openTask(url.searchParams.get('task'),Number(url.searchParams.get('week')));}
  });
  idle();
})();
