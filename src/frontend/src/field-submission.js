/* Field submission: confirmation policy, form and retry-safe photo upload. */
((root)=>{
  'use strict';
  function submissionCheck(task,progress,locale='ko'){
    if(!Number.isFinite(progress)||progress<0||progress>100)throw Error('진행률은 0~100 사이의 숫자여야 합니다.');
    const context=task.submission_context,last=task.latest_submission?.details?.kind==='weekly_snapshot'?null:task.latest_submission;
    const before=context?context.previous_progress_percent:last?.details?.progress_percent;
    const completed=context?context.requires_completed_confirmation===true:task.status==='confirmed';
    const decrease=Number.isFinite(before)&&progress<before,en=locale.startsWith('en'),messages=[];
    if(completed)messages.push(en?'HQ previously confirmed this task as completed. Submit new evidence for another review?':'본사에서 완료 확인한 작업입니다. 새 증빙으로 다시 보고하시겠습니까?');
    if(decrease)messages.push(en?`Progress decreases from the previous report of ${before}% to ${progress}%. Submit this value?`:`진행률이 직전 보고 ${before}%에서 ${progress}%로 낮아집니다. 이 수치로 보고하시겠습니까?`);
    return {title:en?'Confirm submission':'제출 내용 확인',message:messages.join('\n'),acceptLabel:en?'Confirm and submit':'확인하고 제출',cancelLabel:en?'Go back':'돌아가기',
      confirmation:messages.length?{previous_submission_id:context?(context.previous_submission_id??null):(last?.id??null),
        completion_event_id:context?.completion_event_id??null,completed_task:completed,progress_decrease:decrease}:null};
  }
  function markup(){return '<form id="api-report"><div class="field-label"><label for="api-photo">01 사진 증빙</label></div><div class="field-photo"><img id="api-preview" alt="제출할 사진" hidden><div id="photo-empty"><span>＋</span><strong>작업 상태를 촬영해 주세요</strong></div></div><div class="field-photo-actions"><label class="field-upload" for="api-photo">사진 촬영 · 선택<input id="api-photo" type="file" accept="image/jpeg,image/png,image/webp" capture="environment"></label></div><label class="api-captured">촬영 시각 · 기기 시간<input type="datetime-local" id="api-captured" required></label><div class="field-label"><label for="progress">02 작업 진행률</label><span>작업 전체 기준 · 기본 100%</span></div><div class="field-progress"><input id="progress" type="number" min="0" max="100" step="any" inputmode="decimal" value="100" required><span>%</span><strong id="progress-label">설치 완료 보고</strong></div><div class="field-quick">'+[0,25,50,75,100].map(n=>'<button type="button" data-percent="'+n+'" aria-pressed="'+(n===100)+'">'+n+'%</button>').join('')+'</div><div class="field-label"><label for="reason">03 작업 내용 · 남은 작업</label><span id="reason-hint">선택</span></div><textarea id="reason" rows="3" maxlength="4000"></textarea><p class="field-error" role="alert"></p><button class="field-send" id="api-send">100% 완료 확인 요청 보내기</button><p class="field-note">100% 보고는 본사 확인 후 완료 처리됩니다.</p></form>';}
  function confirmSubmission(check,U,esc){
    if(!check.message)return Promise.resolve(true);
    return new Promise(resolve=>{
      const dialog=U.dialog(check.title,'<p class="submission-confirm-message">'+esc(check.message).replaceAll('\n','<br>')+'</p><div class="request-actions"><button type="button" class="secondary" data-submit-cancel>'+esc(check.cancelLabel)+'</button><button type="button" class="primary" data-submit-confirm>'+esc(check.acceptLabel)+'</button></div>',{onClose:()=>resolve(false)});
      dialog.el.querySelector('[data-submit-cancel]').onclick=dialog.close;
      dialog.el.querySelector('[data-submit-confirm]').onclick=()=>{resolve(true);dialog.close();};
    });
  }
  function bind({form,api,site,code,scheduleId,id,periodStart,handoff,ui:U,escape:esc,isCurrent,refresh}){
    const $=selector=>form.querySelector(selector);let disposed=false,photoUrl=null;
    let photo,uploaded,uploadId,submissionId=crypto.randomUUID(),photoVersion=0,submitting=false,committed=false,preparedSubmission=null;
    const local=new Date();local.setMinutes(local.getMinutes()-local.getTimezoneOffset());$('#api-captured').value=local.toISOString().slice(0,16);
      const send = $('#api-send'), alert = form.querySelector('[role=alert]');
      const active = () => !disposed && form.isConnected && isCurrent();
      const canSubmit = site.role === 'field';
      send.disabled = true;
      $('#api-photo').onchange = async e => {
        const version = ++photoVersion, selected = e.target.files[0];
        photo = uploaded = null;
        send.disabled = true;
        if (photoUrl) URL.revokeObjectURL(photoUrl);
        photoUrl = null;
        $('#api-preview').removeAttribute('src'); $('#api-preview').hidden = true; $('#photo-empty').hidden = false;
        if (!selected) { alert.textContent = ''; return; }
        alert.textContent = '사진을 준비하는 중…';
        try {
          const blob = await U.photoFile(selected, {asBlob:true});
          if (!active() || version !== photoVersion) return;
          photo = new File([blob], 'evidence.jpg', {type:'image/jpeg'});
          photoUrl = URL.createObjectURL(photo); $('#api-preview').src = photoUrl; $('#api-preview').hidden = false; $('#photo-empty').hidden = true;
          uploadId = crypto.randomUUID(); submissionId = crypto.randomUUID();
          send.disabled = !canSubmit;
          alert.textContent = '';
        } catch(error) { if (active() && version === photoVersion) alert.textContent = error.message; }
      };
      const progress = $('#progress');
      const captured=$('#api-captured').value;
      const isDirty=()=>active()&&!committed&&(submitting||!!photo||!!$('#api-photo').files?.length||progress.valueAsNumber!==100||!!$('#reason').value||$('#api-captured').value!==captured);
      function updateProgress() {
        const done = progress.valueAsNumber === 100;
        $('#reason').required = !done; $('#reason-hint').textContent = done?'선택':'남은 작업 사유 필수';
        $('#progress-label').textContent = done?'설치 완료 보고':'진행 중 보고';
        $('#api-send').textContent = done?'100% 완료 확인 요청 보내기':'진행률 '+progress.value+'% 보고 보내기';
        form.querySelectorAll('[data-percent]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.percent)===progress.valueAsNumber)));
        submissionId = crypto.randomUUID();
      }
      progress.oninput = updateProgress;
      form.querySelectorAll('[data-percent]').forEach(b=>b.onclick=()=>{progress.value=b.dataset.percent;updateProgress();});
      $('#reason').oninput = () => { submissionId=crypto.randomUUID(); };
      $('#api-captured').oninput = () => { submissionId=crypto.randomUUID(); };
      if (site.role!=='field') { $('#api-send').disabled=true; $('#api-report [role=alert]').textContent='현장 담당자 계정으로 연결하면 제출할 수 있습니다.'; }
      form.onsubmit = async e => {
        e.preventDefault();
        if (!active() || !canSubmit || !photo || submitting || committed) return;
        submitting = true;
        const controls = Array.from(form.elements).filter(control => !control.disabled);
        for (const control of controls) control.disabled = true;
        try {
          const payload = {id:submissionId, progress_percent:progress.valueAsNumber, reporting_week_start:periodStart,
            captured_at:new Date($('#api-captured').value).toISOString(), body:$('#reason').value, observation_id:handoff?.observation_id||null};
          if(!preparedSubmission||preparedSubmission.id!==submissionId){
            api.invalidate();
            const currentTask=await api.taskDetail(code,scheduleId,id);
            if(!active())return;
            const check=submissionCheck(currentTask,payload.progress_percent,window.AlohaI18n?.locale?.()||'ko');
            if(!(await confirmSubmission(check,U,esc))){alert.textContent='전송을 취소했습니다. 입력한 내용은 유지됩니다.';return;}
            if(!active()||payload.id!==submissionId)return;
            preparedSubmission={...payload,...(check.confirmation?{confirmation:check.confirmation}:{})};
          }
          alert.textContent = '사진과 진행률을 보내는 중…';
          uploaded ||= await api.upload(code, photo, {id:uploadId});
          await api.submit(code,scheduleId,id,{...preparedSubmission,photo_file_ids:[uploaded.id]});
          committed = true;
          U.toast('사진과 진행률을 본사에 보냈습니다.');
          if (active()) {
            alert.textContent = '전송 완료 · 작업 목록을 갱신하고 있습니다.';
            for (const control of controls) control.disabled=false;
            send.disabled=true;
            try { await refresh(); }
            catch(error) { if (active()) alert.textContent='전송은 완료됐습니다. 작업 목록으로 돌아가 새로고침해 주세요.'; }
          }
        } catch(error) { if(error.status===409){preparedSubmission=null;submissionId=crypto.randomUUID();}if (active()) alert.textContent=error.message; }
        finally { submitting=false; for (const control of controls) control.disabled=false; if(committed&&active())send.disabled=true; }
      };
    return {isDirty,dispose(){disposed=true;photoVersion++;if(photoUrl)URL.revokeObjectURL(photoUrl);photoUrl=null;photo=null;}};
  }
  const api={submissionCheck,markup,bind,confirmSubmission};
  if(typeof module!=='undefined')module.exports=api;else root.FieldSubmission=api;
})(typeof window==='undefined'?globalThis:window);
