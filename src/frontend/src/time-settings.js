(() => {
  const P=window.AlohaPreferences,T=window.SiteTime,U=window.DemoUI,esc=window.ALOHA.esc;
  function open(){
    const settings=P.read(),sites=P.sites();
    const d=U.dialog('기준 도시 · 시각 설정',`<form id="time-settings-form" class="time-settings-form">
      <p>현지 시각과 비교할 기준 매장을 선택하세요. 시간은 현재 시각으로 자동 갱신됩니다.</p>
      <label>기준 도시 · 매장<select name="baseSite">${sites.map(s=>`<option value="${esc(s.id)}" ${s.id===settings.baseSiteId?'selected':''}>${esc(s.name)}</option>`).join('')}</select></label>
      <p class="time-preview" aria-live="polite"></p><h3>매장별 현지 시간대</h3>
      <p class="muted">지역 이름으로 지정하면 서머타임도 자동 반영됩니다. 예: Asia/Seoul, America/Los_Angeles</p>
      <datalist id="timezone-options">${[...new Set(['Asia/Seoul','America/Los_Angeles','America/New_York','Europe/London','Europe/Berlin','Asia/Singapore','Asia/Hong_Kong','Asia/Beirut','Australia/Sydney',...sites.map(s=>s.timeZone).filter(Boolean)])].map(z=>`<option value="${esc(z)}"></option>`).join('')}</datalist>
      <div class="timezone-fields">${sites.map(s=>`<label>${esc(s.name)}<input data-zone="${esc(s.id)}" value="${esc(P.site(s.id).timeZone||'')}" list="timezone-options" placeholder="시간대 미설정" autocomplete="off"></label>`).join('')}</div>
      <p class="settings-scope">기준 도시를 바꿔도 공정표의 날짜와 주차는 변경되지 않습니다.</p>
      <p class="form-error" role="alert"></p><div class="demo-actions"><button type="button" id="cancel-time-settings" class="secondary">취소</button><button class="primary">설정 저장</button></div></form>`);
    const form=d.el.querySelector('form');
    const preview=()=>{
      const site=sites.find(s=>s.id===form.elements.baseSite.value),input=[...form.querySelectorAll('[data-zone]')].find(x=>x.dataset.zone===site.id);
      const clock=T.read(input.value);
      form.querySelector('.time-preview').textContent=clock.local?`${site.name} · ${clock.local} · ${clock.offset}`:'기준 매장의 시간대를 입력해 주세요.';
    };
    form.oninput=preview;preview();
    form.querySelector('#cancel-time-settings').onclick=d.close;
    form.onsubmit=e=>{e.preventDefault();try{
      const zones={};form.querySelectorAll('[data-zone]').forEach(i=>{if(i.value.trim())zones[i.dataset.zone]=i.value.trim();});
      P.save({baseSiteId:form.elements.baseSite.value,zones});d.close();U.toast('기준 매장과 시간 설정을 저장했습니다.');
    }catch(error){form.querySelector('.form-error').textContent=error.message;}};
  }
  function mount(){
    const controls=document.querySelector('#home-time-settings');
    if(!controls||controls.querySelector('#time-settings'))return;
    const button=document.createElement('button');button.id='time-settings';button.type='button';button.textContent='기준 도시 · 시각 설정';button.onclick=open;controls.append(button);
  }
  window.AlohaTimeSettings={mount};
  document.addEventListener('DOMContentLoaded',mount);
})();
