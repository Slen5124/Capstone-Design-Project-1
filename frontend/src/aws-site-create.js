/* Use the store's coordinates, never the user's browser time zone. */
window.AWSSiteCreate=({api,onCreated})=>{
  const U=window.DemoUI,id=crypto.randomUUID();
  let submitting=false,registered=null,manualZone=false,zoneVersion=0,zoneTimer,zonePromise=Promise.resolve(),closed=false,body;
  const field=(name,label,extra='')=>'<label>'+label+'<input name="'+name+'" '+extra+'></label>';
  const d=U.dialog('새 매장 추가','<form id="aws-new-site-form" class="store-create-form"><p class="store-intro">매장 이름과 위치를 입력해 주세요. 현지 시간대는 위치에 맞춰 자동으로 설정됩니다.</p><section><h3><span>1</span> 기본 정보</h3><div class="new-store-fields">'+
    field('name','매장명','required maxlength="120" placeholder="예: 알로 서울 도산" autocomplete="organization"')+
    field('country','국가','required maxlength="100" placeholder="예: 대한민국" autocomplete="country-name"')+
    field('city','도시','required maxlength="100" placeholder="예: 서울" autocomplete="address-level2"')+
    '</div></section><section><h3><span>2</span> 매장 위치</h3><p class="muted">지도에서 매장 위치를 눌러 주세요. 정확한 위치는 좌표로 조정할 수 있습니다.</p><div class="new-store-map"></div><p class="store-location-status" role="status">아직 위치를 선택하지 않았습니다.</p><details class="coordinate-settings"><summary>위도·경도 직접 입력</summary><div class="new-store-fields">'+
    field('latitude','위도','type="number" required min="-90" max="90" step="any" placeholder="예: 37.52"')+
    field('longitude','경도','type="number" required min="-180" max="180" step="any" placeholder="예: 127.03"')+
    '</div></details><div class="store-zone-row">'+field('timezone','현지 시간대','required readonly maxlength="100" placeholder="위치를 선택하면 자동 설정"')+'<button type="button" class="secondary" data-zone-mode>직접 변경</button></div><p class="muted" data-zone-hint>해당 지역의 서머타임도 자동으로 적용됩니다.</p></section><section><h3><span>3</span> 공정표 연결 <small>선택</small></h3><label class="store-pdf">공정표 PDF<input name="schedule_pdf" type="file" accept="application/pdf,.pdf"></label><p class="muted">20MiB 이하 PDF를 올리면 추출을 시작하고 처리 이력을 남깁니다. 나중에 추가해도 됩니다.</p></section><details class="store-extra"><summary>추가 설정 · 매장 코드 / 카메라 주소</summary><div class="new-store-fields">'+
    field('code','매장 코드 (선택)','maxlength="64" pattern="[a-z0-9][a-z0-9_-]{1,63}" placeholder="비워 두면 자동 생성"')+
    field('camera_url','카메라 주소 (선택)','type="url" maxlength="1000" placeholder="https://app.oxblue.com/..."')+
    '</div><p class="muted">카메라 주소만 저장하며 사진 자동 수집은 별도로 연결합니다.</p></details><p class="form-error" role="alert"></p><div class="demo-actions"><button type="button" class="secondary" data-cancel>취소</button><button type="submit" class="primary">매장 등록</button></div></form>',{wide:true,onClose:()=>{closed=true;zoneVersion++;clearTimeout(zoneTimer)}});
  const form=d.el.querySelector('form'),error=form.querySelector('.form-error'),submit=form.querySelector('[type=submit]'),zoneHint=form.querySelector('[data-zone-hint]'),position=form.querySelector('.store-location-status');
  function updateZone(){
    clearTimeout(zoneTimer);
    const lat=form.elements.latitude.value,lon=form.elements.longitude.value;
    if(manualZone||!lat||!lon)return Promise.resolve();
    const version=++zoneVersion;form.elements.timezone.value='';zoneHint.textContent='위치에 맞는 시간대를 확인하고 있습니다.';submit.disabled=true;
    zonePromise=api.siteTimezone(Number(lat),Number(lon)).then(value=>{
      if(closed||manualZone||version!==zoneVersion)return;
      form.elements.timezone.value=value.timezone;zoneHint.textContent='위치 기준 자동 설정 · '+value.timezone;
    }).catch(()=>{if(!closed&&version===zoneVersion)zoneHint.textContent='시간대를 찾지 못했습니다. 위치를 확인하거나 직접 변경해 주세요.'})
      .finally(()=>{if(!closed&&version===zoneVersion)submit.disabled=submitting});
    return zonePromise;
  }
  function pointChanged(){
    position.textContent='선택한 위치 · '+form.elements.latitude.value+', '+form.elements.longitude.value;
    zoneVersion++;clearTimeout(zoneTimer);zoneTimer=setTimeout(updateZone,200);
  }
  ['latitude','longitude'].forEach(key=>form.elements[key].addEventListener('input',pointChanged));
  form.querySelector('[data-zone-mode]').onclick=e=>{
    manualZone=!manualZone;zoneVersion++;form.elements.timezone.readOnly=!manualZone;
    e.currentTarget.textContent=manualZone?'자동 설정 사용':'직접 변경';submit.disabled=submitting;
    if(manualZone){zoneHint.textContent='직접 지정한 시간대를 사용합니다.';form.elements.timezone.focus()}else updateZone();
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
    clearTimeout(zoneTimer);if(!manualZone&&!registered&&!form.elements.timezone.value)await updateZone();else await zonePromise;
    if(!form.elements.timezone.value){error.textContent='지도에서 위치를 선택하거나 현지 시간대를 직접 지정해 주세요.';return}
    const pdf=form.elements.schedule_pdf.files[0];if(pdf&&(pdf.size>20*1024*1024||!pdf.name.toLowerCase().endsWith('.pdf'))){error.textContent='공정표 PDF는 20MiB 이하로 올려 주세요.';return}
    submitting=true;submit.disabled=true;form.querySelectorAll('input').forEach(e=>e.readOnly=true);
    body??=Object.fromEntries(new FormData(form));delete body.schedule_pdf;body={...body,id,latitude:Number(body.latitude),longitude:Number(body.longitude)};
    try{
      registered??=await api.createSite(body);const upload=pdf?await api.uploadSchedule(registered.code,pdf):null;
      await onCreated(registered);d.close();U.toast('새 매장을 등록했습니다.');
      if(upload)AWSScheduleIntake({api,site:registered,onComplete:()=>onCreated(registered)});
    }catch(err){error.textContent=(registered?'매장은 저장되었습니다. 공정표 접수 상태를 확인하고 다시 시도하세요. ':'')+err.message;if(!registered&&err.status&&err.status<500){body=null;form.querySelectorAll('input').forEach(e=>e.readOnly=false);form.elements.timezone.readOnly=!manualZone}}
    finally{submitting=false;submit.disabled=false}
  };
  form.elements.name.focus();return d;
};
