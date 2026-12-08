/* Use the store's coordinates, never the user's browser time zone. */
window.AWSSiteCreate=({api,onCreated})=>{
  const U=window.DemoUI,id=crypto.randomUUID();
  let submitting=false,registered=null,zoneVersion=0,zoneTimer,zonePromise=Promise.resolve(),closed=false,body,map=null;
  let lookupPending=false,pendingKey='',resolvedKey='';
  const manual={country:false,city:false,timezone:false};
  const cityNames={'Asia/Seoul':'서울','Asia/Tokyo':'도쿄','Asia/Shanghai':'상하이|중국','Asia/Hong_Kong':'홍콩','Asia/Singapore':'싱가포르','Asia/Taipei':'타이베이','Asia/Bangkok':'방콕','Asia/Dubai':'두바이','Europe/London':'런던','Europe/Paris':'파리','Europe/Berlin':'베를린','Europe/Rome':'로마','Europe/Madrid':'마드리드','America/Los_Angeles':'로스앤젤레스|LA|브레아|Brea|라스베이거스|Las Vegas','America/New_York':'뉴욕|피츠버그|Pittsburgh','America/Chicago':'시카고','America/Denver':'덴버','America/Phoenix':'피닉스','America/Toronto':'토론토','America/Vancouver':'밴쿠버','Pacific/Honolulu':'호놀룰루|하와이','Australia/Sydney':'시드니','Australia/Melbourne':'멜버른','Australia/Perth':'퍼스','Pacific/Auckland':'오클랜드','Etc/UTC':'UTC'};
  const zones=[...new Set([...(Intl.supportedValuesOf?.('timeZone')||[]),...Object.keys(cityNames)])].sort();
  const zoneList='store-timezone-options-'+id;
  const field=(name,label,extra='')=>'<label>'+label+'<input name="'+name+'" '+extra+'></label>';
  const d=U.dialog('새 매장 추가','<form id="aws-new-site-form" class="store-create-form"><p class="store-intro">매장 이름과 좌표를 입력해 주세요. 국가, 도시, 시간대는 위치 기준으로 자동 설정되며 직접 변경할 수 있습니다.</p><section><h3><span>1</span> 기본 정보</h3><div class="new-store-fields">'+
    field('name','매장명 (한국어)','required maxlength="120" placeholder="예: 알로 서울 도산" autocomplete="organization" lang="ko"')+
    field('name_en','매장명 (영어)','required maxlength="120" placeholder="예: Alo Seoul Dosan" lang="en"')+
    '</div></section><section><h3><span>2</span> 매장 위치</h3><p class="muted">위도와 경도를 직접 입력해 주세요. 지도에 입력한 위치가 표시됩니다.</p><div class="coordinate-settings new-store-fields">'+
    field('latitude','위도','type="number" required min="-90" max="90" step="any" placeholder="예: 37.52"')+
    field('longitude','경도','type="number" required min="-180" max="180" step="any" placeholder="예: 127.03"')+
    '</div><div class="new-store-map"></div><p class="store-location-status" role="status">위도와 경도를 입력해 주세요.</p><div class="new-store-fields">'+
    field('country','국가','required maxlength="100" placeholder="예: 대한민국" autocomplete="country-name"')+
    field('city','도시','required maxlength="100" placeholder="예: 서울" autocomplete="address-level2"')+
    '</div><div class="store-zone-row">'+field('timezone','현지 시간대 · 도시/지역 검색','required list="'+zoneList+'" maxlength="100" autocomplete="off" spellcheck="false" placeholder="서울, London, Asia/Seoul 검색"')+'<button type="button" class="secondary" data-zone-mode>위치로 자동 설정</button></div><datalist id="'+zoneList+'">'+zones.map(zone=>'<option value="'+zone+'" label="'+zone.split('/').at(-1).replaceAll('_',' ')+' '+(cityNames[zone]||'').replaceAll('|',' ')+'"></option>').join('')+'</datalist><p class="muted" data-zone-hint aria-live="polite">좌표를 입력하면 국가, 도시, 시간대를 자동으로 확인합니다.</p><p class="muted">도시는 가까운 도시를 제안하므로 확인·수정해 주세요. 찾지 못한 값은 직접 입력할 수 있습니다. 출처: <a href="https://www.geonames.org/" target="_blank" rel="noopener noreferrer">GeoNames</a></p></section><section><h3><span>3</span> 공정표 연결 <small>선택</small></h3><label class="store-pdf">공정표 PDF<input name="schedule_pdf" type="file" accept="application/pdf,.pdf"></label><p class="muted">20MiB 이하 PDF의 텍스트에서 일정 초안을 추출하며 본사 검토 후 등록됩니다. 스캔 PDF는 지원하지 않습니다. 나중에 추가해도 됩니다.</p></section><section class="store-camera"><h3><span>4</span> 카메라 연결 <small>선택</small></h3><label>카메라 종류<select name="camera_type"><option value="oxblue">OxBlue</option><option value="ip_camera">IP 카메라</option></select></label><div data-oxblue-url>'+field('camera_url','OxBlue 링크 (선택)','type="url" maxlength="1000" placeholder="https://app.oxblue.com/..."')+'</div><p class="store-camera-status" data-camera-status role="status"></p></section><details class="store-extra"><summary>추가 설정 · 매장 코드</summary><div class="new-store-fields">'+
    field('code','매장 코드 (선택)','maxlength="64" pattern="[a-z0-9][a-z0-9_-]{1,63}" placeholder="비워 두면 자동 생성"')+
    '</div></details><p class="form-error" role="alert"></p><div class="demo-actions"><button type="button" class="secondary" data-cancel>취소</button><button type="submit" class="primary">매장 등록</button></div></form>',{wide:true,onClose:()=>{closed=true;zoneVersion++;clearTimeout(zoneTimer)}});
  const form=d.el.querySelector('form'),error=form.querySelector('.form-error'),submit=form.querySelector('[type=submit]'),zoneHint=form.querySelector('[data-zone-hint]'),position=form.querySelector('.store-location-status');
  const cameraType=form.elements.camera_type,cameraURL=form.elements.camera_url;
  function updateCamera(){
    const pending=cameraType.value==='ip_camera';
    form.querySelector('[data-oxblue-url]').hidden=pending;cameraURL.disabled=pending;
    if(pending)cameraURL.value='';
    form.querySelector('[data-camera-status]').textContent=pending?'연결 대기 · 카메라 정보 수신 후 설정합니다. 사진 수집은 시작되지 않습니다.':'링크만 저장합니다. 사진 자동 수집은 별도로 연결합니다.';
  }
  cameraType.onchange=updateCamera;updateCamera();
  function resolveZone(){
    const text=form.elements.timezone.value.trim(),key=text.toLowerCase().replaceAll('_',' ');
    const matches=zones.filter(zone=>zone.toLowerCase().replaceAll('_',' ')===key||zone.split('/').at(-1).toLowerCase().replaceAll('_',' ')===key||(cityNames[zone]||'').toLowerCase().split('|').includes(key));
    const zone=matches.length===1?matches[0]:text;
    try{if(!/^[A-Za-z][A-Za-z0-9_+-]*(?:\/[A-Za-z0-9_+-]+)+$/.test(zone))throw Error();new Intl.DateTimeFormat('en',{timeZone:zone});form.elements.timezone.value=zone;form.elements.timezone.setCustomValidity('');return true}
    catch{form.elements.timezone.setCustomValidity('검색 목록에서 현지 시간대를 선택해 주세요.');return false}
  }
  function coordinates(){
    const lat=form.elements.latitude.value,lon=form.elements.longitude.value;
    if(lat===''||lon==='')return null;
    const latitude=Number(lat),longitude=Number(lon);
    return Number.isFinite(latitude)&&Number.isFinite(longitude)&&Math.abs(latitude)<=90&&Math.abs(longitude)<=180?{latitude,longitude}:null;
  }
  function paintLocation(point){
    if(!map)return;
    map.querySelector('.location-pin')?.remove();
    if(!point)return;
    const pin=document.createElementNS('http://www.w3.org/2000/svg','circle');
    pin.classList.add('location-pin');pin.setAttribute('cx',(point.longitude+180)*1000/360);pin.setAttribute('cy',(90-point.latitude)*500/180);
    pin.setAttribute('r','8');pin.setAttribute('fill','#146a47');map.append(pin);
  }
  ['country','city','timezone'].forEach(key=>form.elements[key].addEventListener('input',()=>{
    manual[key]=true;
    if(key==='timezone'){
      form.elements.timezone.setCustomValidity('');
      zoneHint.textContent='직접 선택한 시간대가 우선합니다. 위치 기준으로 바꾸려면 자동 설정을 누르세요.';
    }
  }));
  form.elements.timezone.onchange=()=>{if(resolveZone())zoneHint.textContent='직접 선택한 '+form.elements.timezone.value+'가 우선합니다. 위치 기준으로 바꾸려면 자동 설정을 누르세요.'};
  function updateZone(force=false){
    clearTimeout(zoneTimer);
    const point=coordinates();
    if(!point){zoneHint.textContent='유효한 위도와 경도를 입력하거나 필요한 값을 직접 입력하세요.';submit.disabled=submitting;return Promise.resolve()}
    const key=point.latitude+','+point.longitude;
    if(lookupPending&&pendingKey===key)return zonePromise;
    if(!force&&resolvedKey===key)return Promise.resolve();
    if(!force&&Object.values(manual).every(Boolean))return Promise.resolve();
    const version=++zoneVersion;
    pendingKey=key;lookupPending=true;zoneHint.textContent='입력한 위치를 확인하고 있습니다.';submit.disabled=true;
    zonePromise=Promise.resolve().then(()=>api.siteTimezone(point.latitude,point.longitude)).then(value=>{
      if(closed||version!==zoneVersion)return;
      for(const field of ['country','city','timezone']){
        if(!manual[field]&&typeof value?.[field]==='string')form.elements[field].value=value[field].trim();
      }
      resolvedKey=key;
      const missing=['country','city','timezone'].filter(field=>!form.elements[field].value.trim());
      zoneHint.textContent=missing.some(field=>field==='country'||field==='city')?'입력한 위치가 바다이거나 인근 도시를 찾지 못했습니다. 좌표를 확인하거나 직접 입력해 주세요.':missing.length?'일부 위치 정보를 찾지 못했습니다. 확인 후 직접 입력해 주세요.':'위치 기준 자동 설정 · 가까운 도시가 맞는지 확인해 주세요.';
    }).catch(()=>{if(!closed&&version===zoneVersion)zoneHint.textContent='자동 조회에 실패했습니다. 국가, 도시, 시간대를 직접 입력해 주세요.'})
      .finally(()=>{if(!closed&&version===zoneVersion){lookupPending=false;pendingKey='';submit.disabled=submitting}});
    return zonePromise;
  }
  function pointChanged(){
    const point=coordinates();
    position.textContent=point?'입력한 위치 · '+form.elements.latitude.value+', '+form.elements.longitude.value:'유효한 위도(-90~90)와 경도(-180~180)를 입력해 주세요.';
    paintLocation(point);
    zoneVersion++;clearTimeout(zoneTimer);lookupPending=false;pendingKey='';resolvedKey='';
    for(const field of ['country','city','timezone'])if(!manual[field])form.elements[field].value='';
    form.elements.timezone.setCustomValidity('');
    zoneHint.textContent=point?'입력한 위치를 확인합니다.':'유효한 위도와 경도를 입력해 주세요.';
    submit.disabled=submitting;
    if(point)zoneTimer=setTimeout(updateZone,200);
  }
  ['latitude','longitude'].forEach(key=>{
    const input=form.elements[key];
    input.addEventListener('input',pointChanged);
    input.addEventListener('wheel',event=>{if(document.activeElement===input)event.preventDefault()}, {passive:false});
  });
  form.querySelector('[data-zone-mode]').onclick=()=>{
    if(submitting||registered)return;
    manual.timezone=false;form.elements.timezone.value='';form.elements.timezone.setCustomValidity('');
    updateZone(true);
  };
  const original=document.querySelector('#world-map');
  if(original){
    map=original.cloneNode(true);map.setAttribute('viewBox','0 0 1000 500');map.querySelector('#map-markers')?.replaceChildren();map.removeAttribute('id');map.removeAttribute('aria-labelledby');map.querySelectorAll('[id]').forEach(e=>e.removeAttribute('id'));
    map.querySelectorAll('.map-site,.map-site-popup,.location-pin').forEach(e=>e.remove());map.setAttribute('aria-label','입력한 매장 좌표의 위치 지도');map.style.cssText='width:100%;height:auto;pointer-events:none';
    form.querySelector('.new-store-map').append(map);
  }
  form.querySelector('[data-cancel]').onclick=()=>{if(!submitting)d.close()};
  form.onsubmit=async e=>{
    e.preventDefault();if(submitting)return;error.textContent='';
    submitting=true;submit.disabled=true;
    try{
    const chosenPoint=coordinates();
    if(!chosenPoint)throw Error('유효한 위도와 경도를 직접 입력해 주세요.');
    clearTimeout(zoneTimer);if(!registered)await updateZone();
    if(closed)return;
    const currentPoint=coordinates();
    if(!currentPoint||currentPoint.latitude!==chosenPoint.latitude||currentPoint.longitude!==chosenPoint.longitude)throw Error('좌표가 변경되었습니다. 위치를 확인한 뒤 다시 등록해 주세요.');
    if(!form.elements.country.value.trim()||!form.elements.city.value.trim())throw Error('국가와 도시를 확인하거나 직접 입력해 주세요.');
    if(!form.elements.timezone.value)throw Error('현지 시간대를 확인하거나 직접 지정해 주세요.');
    if(!resolveZone()){form.elements.timezone.reportValidity();throw Error('검색 목록에서 유효한 현지 시간대를 선택해 주세요.')}
    if(!form.elements.name.value.trim()||!form.elements.name_en.value.trim())throw Error('매장명을 한국어와 영어로 입력해 주세요.');
    const pdf=form.elements.schedule_pdf.files[0];if(pdf&&(pdf.size>20*1024*1024||!pdf.name.toLowerCase().endsWith('.pdf')))throw Error('공정표 PDF는 20MiB 이하로 올려 주세요.');
    form.querySelectorAll('input').forEach(e=>e.readOnly=true);
    body??=Object.fromEntries(new FormData(form));delete body.schedule_pdf;body={...body,id,name:body.name.trim(),name_ko:body.name.trim(),name_en:body.name_en.trim(),camera_type:cameraType.value,camera_url:cameraType.value==='ip_camera'?'':body.camera_url,latitude:Number(body.latitude),longitude:Number(body.longitude)};cameraType.disabled=true;
      registered??=await api.createSite(body);const upload=pdf?await api.uploadSchedule(registered.code,pdf):null;
      await onCreated(registered);d.close();U.toast(cameraType.value==='ip_camera'?'새 매장을 등록했습니다. IP 카메라는 연결 대기 중입니다.':'새 매장을 등록했습니다. OxBlue 사진 수집은 별도 연결 후 시작됩니다.');
      if(upload)AWSScheduleIntake({api,site:registered,onComplete:()=>onCreated(registered)});
    }catch(err){error.textContent=(registered?'매장은 저장되었습니다. 공정표 접수 상태를 확인하고 다시 시도하세요. ':'')+err.message;if(!registered&&err.status&&err.status<500){body=null;cameraType.disabled=false;form.querySelectorAll('input').forEach(e=>e.readOnly=false)}}
    finally{submitting=false;submit.disabled=false}
  };
  form.elements.name.focus();return d;
};
