/* Use the store's coordinates, never the user's browser time zone. */
window.AWSSiteCreate=({api,onCreated})=>{
  const U=window.DemoUI,id=crypto.randomUUID();
  let submitting=false,registered=null,manualZone=false,zoneVersion=0,zoneTimer,zonePromise=Promise.resolve(),closed=false,body;
  const cityNames={'Asia/Seoul':'서울','Asia/Tokyo':'도쿄','Asia/Shanghai':'상하이|중국','Asia/Hong_Kong':'홍콩','Asia/Singapore':'싱가포르','Asia/Taipei':'타이베이','Asia/Bangkok':'방콕','Asia/Dubai':'두바이','Europe/London':'런던','Europe/Paris':'파리','Europe/Berlin':'베를린','Europe/Rome':'로마','Europe/Madrid':'마드리드','America/Los_Angeles':'로스앤젤레스|LA|브레아|Brea|라스베이거스|Las Vegas','America/New_York':'뉴욕|피츠버그|Pittsburgh','America/Chicago':'시카고','America/Denver':'덴버','America/Phoenix':'피닉스','America/Toronto':'토론토','America/Vancouver':'밴쿠버','Pacific/Honolulu':'호놀룰루|하와이','Australia/Sydney':'시드니','Australia/Melbourne':'멜버른','Australia/Perth':'퍼스','Pacific/Auckland':'오클랜드','Etc/UTC':'UTC'};
  const zones=[...new Set([...(Intl.supportedValuesOf?.('timeZone')||[]),...Object.keys(cityNames)])].sort();
  const zoneList='store-timezone-options-'+id;
  const field=(name,label,extra='')=>'<label>'+label+'<input name="'+name+'" '+extra+'></label>';
  const d=U.dialog('새 매장 추가','<form id="aws-new-site-form" class="store-create-form"><p class="store-intro">매장 이름과 위치를 입력해 주세요. 현지 시간대는 위치에 맞춰 자동으로 설정됩니다.</p><section><h3><span>1</span> 기본 정보</h3><div class="new-store-fields">'+
    field('name','매장명','required maxlength="120" placeholder="예: 알로 서울 도산" autocomplete="organization"')+
    field('country','국가','required maxlength="100" placeholder="예: 대한민국" autocomplete="country-name"')+
    field('city','도시','required maxlength="100" placeholder="예: 서울" autocomplete="address-level2"')+
    '</div></section><section><h3><span>2</span> 매장 위치</h3><p class="muted">지도에서 매장 위치를 눌러 주세요. 정확한 위치는 좌표로 조정할 수 있습니다.</p><div class="new-store-map"></div><p class="store-location-status" role="status">아직 위치를 선택하지 않았습니다.</p><details class="coordinate-settings"><summary>위도·경도 직접 입력</summary><div class="new-store-fields">'+
    field('latitude','위도','type="number" required min="-90" max="90" step="any" placeholder="예: 37.52"')+
    field('longitude','경도','type="number" required min="-180" max="180" step="any" placeholder="예: 127.03"')+
    '</div></details><div class="store-zone-row">'+field('timezone','현지 시간대 · 도시/지역 검색','required list="'+zoneList+'" maxlength="100" autocomplete="off" spellcheck="false" placeholder="서울, London, Asia/Seoul 검색"')+'<button type="button" class="secondary" data-zone-mode>위치로 자동 설정</button></div><datalist id="'+zoneList+'">'+zones.map(zone=>'<option value="'+zone+'" label="'+zone.split('/').at(-1).replaceAll('_',' ')+' '+(cityNames[zone]||'').replaceAll('|',' ')+'"></option>').join('')+'</datalist><p class="muted" data-zone-hint aria-live="polite">지도를 선택하면 자동 설정됩니다. 도시·시간대를 검색해 직접 선택할 수도 있습니다.</p></section><section><h3><span>3</span> 공정표 연결 <small>선택</small></h3><label class="store-pdf">공정표 PDF<input name="schedule_pdf" type="file" accept="application/pdf,.pdf"></label><p class="muted">20MiB 이하 PDF의 텍스트에서 일정 초안을 추출하며 본사 검토 후 등록됩니다. 스캔 PDF는 지원하지 않습니다. 나중에 추가해도 됩니다.</p></section><details class="store-extra"><summary>추가 설정 · 매장 코드 / 카메라 주소</summary><div class="new-store-fields">'+
    field('code','매장 코드 (선택)','maxlength="64" pattern="[a-z0-9][a-z0-9_-]{1,63}" placeholder="비워 두면 자동 생성"')+
    field('camera_url','카메라 주소 (선택)','type="url" maxlength="1000" placeholder="https://app.oxblue.com/..."')+
    '</div><p class="muted">카메라 주소만 저장하며 사진 자동 수집은 별도로 연결합니다.</p></details><p class="form-error" role="alert"></p><div class="demo-actions"><button type="button" class="secondary" data-cancel>취소</button><button type="submit" class="primary">매장 등록</button></div></form>',{wide:true,onClose:()=>{closed=true;zoneVersion++;clearTimeout(zoneTimer)}});
  const form=d.el.querySelector('form'),error=form.querySelector('.form-error'),submit=form.querySelector('[type=submit]'),zoneHint=form.querySelector('[data-zone-hint]'),position=form.querySelector('.store-location-status');
  function resolveZone(){
    const text=form.elements.timezone.value.trim(),key=text.toLowerCase().replaceAll('_',' ');
    const matches=zones.filter(zone=>zone.toLowerCase().replaceAll('_',' ')===key||zone.split('/').at(-1).toLowerCase().replaceAll('_',' ')===key||(cityNames[zone]||'').toLowerCase().split('|').includes(key));
    const zone=matches.length===1?matches[0]:text;
    try{if(!/^[A-Za-z][A-Za-z0-9_+-]*(?:\/[A-Za-z0-9_+-]+)+$/.test(zone))throw Error();new Intl.DateTimeFormat('en',{timeZone:zone});form.elements.timezone.value=zone;form.elements.timezone.setCustomValidity('');return true}
    catch{form.elements.timezone.setCustomValidity('검색 목록에서 현지 시간대를 선택해 주세요.');return false}
  }
  form.elements.timezone.addEventListener('input',()=>{
    manualZone=true;zoneVersion++;clearTimeout(zoneTimer);submit.disabled=submitting;
    form.elements.timezone.setCustomValidity('');zoneHint.textContent='검색 목록에서 도시·시간대를 선택하세요. 직접 선택한 시간대가 우선합니다.';
  });
  form.elements.timezone.onchange=()=>{if(resolveZone())zoneHint.textContent='직접 선택한 '+form.elements.timezone.value+'가 우선합니다. 위치 기준으로 바꾸려면 자동 설정을 누르세요.'};
  function updateZone(){
    clearTimeout(zoneTimer);
    const lat=form.elements.latitude.value,lon=form.elements.longitude.value;
    if(manualZone)return Promise.resolve();
    const version=++zoneVersion;form.elements.timezone.value='';form.elements.timezone.setCustomValidity('');
    if(!lat||!lon||!Number.isFinite(Number(lat))||!Number.isFinite(Number(lon))||Math.abs(Number(lat))>90||Math.abs(Number(lon))>180){zoneHint.textContent='지도에서 위치를 선택하거나 도시·시간대를 검색하세요.';submit.disabled=submitting;return Promise.resolve()}
    zoneHint.textContent='위치에 맞는 시간대를 확인하고 있습니다.';submit.disabled=true;
    zonePromise=Promise.resolve().then(()=>api.siteTimezone(Number(lat),Number(lon))).then(value=>{
      if(closed||manualZone||version!==zoneVersion)return;
      form.elements.timezone.value=value.timezone;zoneHint.textContent='위치 기준 자동 설정 · '+value.timezone;
    }).catch(()=>{if(!closed&&version===zoneVersion)zoneHint.textContent='자동 조회에 실패했습니다. 위치를 다시 선택하거나 도시·시간대를 검색해 주세요.'})
      .finally(()=>{if(!closed&&version===zoneVersion)submit.disabled=submitting});
    return zonePromise;
  }
  function pointChanged(){
    position.textContent='선택한 위치 · '+form.elements.latitude.value+', '+form.elements.longitude.value;
    zoneVersion++;clearTimeout(zoneTimer);zoneTimer=setTimeout(updateZone,200);
    if(!manualZone){form.elements.timezone.value='';form.elements.timezone.setCustomValidity('');zoneHint.textContent='위치에 맞는 시간대를 확인합니다.';submit.disabled=submitting}
    else zoneHint.textContent='직접 선택한 시간대가 우선합니다. 새 위치의 시간대를 쓰려면 위치로 자동 설정을 누르세요.';
  }
  ['latitude','longitude'].forEach(key=>form.elements[key].addEventListener('input',pointChanged));
  form.querySelector('[data-zone-mode]').onclick=()=>{
    if(submitting||registered)return;
    manualZone=false;zoneVersion++;updateZone();
  };
  const original=document.querySelector('#world-map');
  if(original){
    const map=original.cloneNode(true);map.setAttribute('viewBox','0 0 1000 500');map.querySelector('#map-markers')?.replaceChildren();map.removeAttribute('id');map.removeAttribute('aria-labelledby');map.querySelectorAll('[id]').forEach(e=>e.removeAttribute('id'));
    map.querySelectorAll('.map-site,.map-site-popup,.location-pin').forEach(e=>e.remove());map.setAttribute('aria-label','매장 위치 선택 지도');map.style.cssText='width:100%;height:auto;cursor:crosshair;touch-action:manipulation';
    map.onclick=e=>{
      if(submitting||registered)return;
      const p=map.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const q=p.matrixTransform(map.getScreenCTM().inverse()),lat=90-q.y/500*180,lon=q.x/1000*360-180;
      if(Math.abs(lat)>90||Math.abs(lon)>180)return;
      form.elements.latitude.value=lat.toFixed(6);form.elements.longitude.value=lon.toFixed(6);pointChanged();
      map.querySelector('.location-pin')?.remove();const pin=document.createElementNS('http://www.w3.org/2000/svg','circle');pin.classList.add('location-pin');pin.setAttribute('cx',q.x);pin.setAttribute('cy',q.y);pin.setAttribute('r','8');pin.setAttribute('fill','#146a47');map.append(pin);
    };form.querySelector('.new-store-map').append(map);
  }
  form.querySelector('[data-cancel]').onclick=()=>{if(!submitting)d.close()};
  form.onsubmit=async e=>{
    e.preventDefault();if(submitting)return;error.textContent='';
    submitting=true;submit.disabled=true;
    try{
    clearTimeout(zoneTimer);if(!manualZone&&!registered)await updateZone();
    if(closed)return;
    if(!form.elements.timezone.value)throw Error('지도에서 위치를 선택하거나 현지 시간대를 직접 지정해 주세요.');
    if(!resolveZone()){form.elements.timezone.reportValidity();throw Error('검색 목록에서 유효한 현지 시간대를 선택해 주세요.')}
    const pdf=form.elements.schedule_pdf.files[0];if(pdf&&(pdf.size>20*1024*1024||!pdf.name.toLowerCase().endsWith('.pdf')))throw Error('공정표 PDF는 20MiB 이하로 올려 주세요.');
    form.querySelectorAll('input').forEach(e=>e.readOnly=true);
    body??=Object.fromEntries(new FormData(form));delete body.schedule_pdf;body={...body,id,latitude:Number(body.latitude),longitude:Number(body.longitude)};
      registered??=await api.createSite(body);const upload=pdf?await api.uploadSchedule(registered.code,pdf):null;
      await onCreated(registered);d.close();U.toast('새 매장을 등록했습니다.');
      if(upload)AWSScheduleIntake({api,site:registered,onComplete:()=>onCreated(registered)});
    }catch(err){error.textContent=(registered?'매장은 저장되었습니다. 공정표 접수 상태를 확인하고 다시 시도하세요. ':'')+err.message;if(!registered&&err.status&&err.status<500){body=null;form.querySelectorAll('input').forEach(e=>e.readOnly=false)}}
    finally{submitting=false;submit.disabled=false}
  };
  form.elements.name.focus();return d;
};
