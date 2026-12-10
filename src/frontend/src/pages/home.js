const sites = window.ALOHA_SITE_CATALOG.map(site => ({ ...site }));
let selected = new URLSearchParams(location.search).get('site') || 'brea';
let picking = false, pendingLocation = null;
const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');
const dialog = document.querySelector('#new-site-dialog');

function openDialog() { dialog.style.display = 'flex'; }
function closeDialog() { dialog.style.display = 'none'; }

function mapSitePosition(site, i) {
  const x = (site.lon + 180) * 1000 / 360;
  const y = (90 - site.lat) * 500 / 180;
  const pos = site.labelPos || [[87, 86], [74, 199], [253, 121]][i] || [
    Math.min(870, x + 15), Math.max(24, Math.min(410, y - 36)),
  ];
  return { x, y, labelX: pos[0], labelY: pos[1] };
}

function mapSiteName(name, max) {
  return esc(name.length > max ? name.slice(0, max - 1) + '…' : name);
}

function mapSiteMarker(site, i) {
  const { x, y, labelX, labelY } = mapSitePosition(site, i);
  const active = site.id === selected;
  const review = site.count ? ' needs-review' : '';
  return `<g role="button" tabindex="0" aria-pressed="${active}" aria-label="${esc(site.name)} 매장 선택"
    class="map-site${active ? ' selected' : ''}${review}" data-map-site="${esc(site.id)}">
    ${active ? '' : `<path class="marker-line" d="M${x},${y}L${labelX + 54},${labelY + 17}"/>`}
    <circle class="marker-dot" cx="${x}" cy="${y}" r="${active ? 7 : 4.5}"/>
    ${active ? '' : `<rect class="label" x="${labelX}" y="${labelY}" width="115" height="34" rx="5"/>
      <text x="${labelX + 12}" y="${labelY + 22}">${mapSiteName(site.name, 7)}</text>
      ${site.count ? `<circle class="marker-count-bg" cx="${labelX + 98}" cy="${labelY + 17}" r="11"/>` : ''}
      <text class="count" text-anchor="middle" x="${labelX + 98}" y="${labelY + 21}">${site.count || (site.reference ? '·' : '✓')}</text>`}
  </g>`;
}

function mapSitePopup(site) {
  const { x, y, labelX, labelY } = mapSitePosition(site, sites.indexOf(site));
  const width = 198, height = 57;
  const above = labelY + 17 < y;
  const left = Math.max(12, Math.min(1000 - width - 12, labelX - (labelX < x ? width - 115 : 0)));
  const top = Math.max(24, Math.min(448 - height, labelY + (above ? 34 - height : 0)));
  return `<g class="map-site-popup">
    <path class="popup-line" d="M${x},${y}L${Math.max(left + 16, Math.min(left + width - 16, x))},${above ? top + height : top}"/>
    <circle class="popup-pin" cx="${x}" cy="${y}" r="8"/>
    <circle class="popup-pin-core" cx="${x}" cy="${y}" r="4.7"/>
    <g transform="translate(${left} ${top})">
      <rect class="popup-box" width="${width}" height="${height}" rx="8"/>
      <text class="popup-title" x="14" y="23">${mapSiteName(site.name, site.count ? 8 : 13)}</text>
      ${site.count ? `<rect class="popup-count" x="134" y="9" width="52" height="21" rx="10.5"/>
        <text class="popup-count-text" x="160" y="23" text-anchor="middle">검토 ${site.count}건</text>` : ''}
      <text id="map-local-clock" x="14" y="44"></text>
    </g>
  </g>`;
}

function updateMapClock(site = sites.find(item => item.id === selected)) {
  const base = window.AlohaPreferences.baseSite();
  const zone = window.AlohaPreferences.site(site?.id)?.timeZone;
  const clock = window.SiteTime.read(zone, new Date(), base.timeZone);
  const localTime = document.querySelector('#site-local-clock');
  const koreaTime = document.querySelector('#site-korea-clock');
  localTime.textContent = clock.local || '시간대 미설정';
  if (clock.local) localTime.dateTime = clock.iso;
  else localTime.removeAttribute('datetime');
  koreaTime.textContent = clock.base;
  koreaTime.dateTime = clock.iso;
  document.querySelector('#site-time-zone').textContent = [clock.zoneName, clock.offset].filter(Boolean).join(' · ');
  document.querySelector('#site-reference-name').textContent = '기준 · ' + base.name;
  document.querySelector('#site-reference-zone').textContent = base.timeZone + ' · ' + clock.baseOffset;
  document.querySelector('#map-local-clock').textContent = clock.local ? '현지 ' + clock.local : '현지 시간대 미설정';
}

function render() {
  document.querySelector('#total-sites').textContent = sites.length;
  const s = sites.find(site => site.id === selected) || sites[0];
  selected = s.id;
  document.querySelector('#map-markers').innerHTML = sites.map(mapSiteMarker).join('') + mapSitePopup(s);
  const markers = document.querySelectorAll('[data-map-site]');
  markers.forEach(marker => {
    marker.onclick = event => {
      if (picking) return;
      event.stopPropagation();
      selected = marker.dataset.mapSite;
      render();
    };
    marker.onkeydown = event => {
      if (picking || !['Enter', ' '].includes(event.key)) return;
      event.preventDefault();
      selected = marker.dataset.mapSite;
      render();
      document.querySelector('.map-site.selected').focus({ preventScroll: true });
    };
  });
  document.querySelector('.popup-link')?.addEventListener('click', event => {
    if (picking) event.preventDefault();
  });
  updateMapClock(s);
  document.querySelector('#selected-name').textContent=s.name;document.querySelector('#selected-city').textContent=s.city+' · '+s.country;document.querySelector('#selected-status').textContent=s.reference?'위치 참고':s.count?'검토 '+s.count+'건':'대기 항목 없음';document.querySelector('#selected-status').className='tag '+(s.reference?'neutral':s.count?'request':'confirmed');document.querySelector('#selected-week').textContent=s.id==='brea'?'제7주':'자료 연결 전';document.querySelector('#selected-gantt').textContent=s.id==='brea'?'79개 작업':'미연결';document.querySelector('#selected-hint').textContent=s.id==='brea'?'피팅룸 조명의 재제출 사진과 스프링클러 기간 요청을 확인해 주세요.':s.reference?'최근 개점 매장 · '+s.opened+' / 위치 참고용입니다. 공사 일정과 검토 데이터는 연결하지 않았습니다.':'매장을 선택했습니다. 공정표를 연결하면 매장별 일정과 보고서를 확인할 수 있습니다.';document.querySelector('#open-site').href=s.id==='brea'?'00-site-overview.html':'#';document.querySelector('#open-site').textContent=s.id==='brea'?'매장 열기 →':'공정표 연결';document.querySelector('.selected-photo').style.display=s.id==='brea'?'block':'none';
}
document.querySelector('#add-site').onclick=openDialog;document.querySelector('.site-add').onclick=e=>{e.preventDefault();openDialog();};document.querySelector('#close-dialog').onclick=closeDialog;document.querySelector('#cancel-dialog').onclick=closeDialog;document.querySelector('#choose-location').onclick=()=>{closeDialog();picking=true;document.querySelector('#map-stage').classList.add('picking');document.querySelector('#picking-hint').style.display='block';};
document.querySelector('#world-map').onclick=e=>{if(!picking)return;const svg=e.currentTarget,p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const local=p.matrixTransform(svg.getScreenCTM().inverse());pendingLocation={lon:local.x/1000*360-180,lat:90-local.y/500*180};picking=false;document.querySelector('#map-stage').classList.remove('picking');document.querySelector('#picking-hint').style.display='none';document.querySelector('#location-status').textContent='위치 선택 완료';openDialog();};
document.querySelector('#new-site-form').onsubmit=e=>{e.preventDefault();if(!pendingLocation){document.querySelector('#form-error').textContent='지도에서 매장 위치를 선택해 주세요.';return;}const name=document.querySelector('#site-name').value.trim(),country=document.querySelector('#site-country').value.trim(),city=document.querySelector('#site-city').value.trim();if(!name||!country||!city)return;const site={id:'new-'+sites.length,name,english:city,city,country,count:0,managerId:document.querySelector('#site-manager-id').value.trim(),managerContact:document.querySelector('#site-manager-contact').value.trim(),oxblue:document.querySelector('#site-oxblue').value.trim(),...pendingLocation};sites.push(site);selected=site.id;const a=document.createElement('a');a.className='site';a.href='#';a.dataset.siteLink=site.id;a.innerHTML='<span class="site-name">'+esc(name)+'<small>'+esc(city)+'</small></span><span class="site-check">✓</span>';a.onclick=ev=>{ev.preventDefault();selected=site.id;render();};document.querySelector('.site-list').append(a);closeDialog();render();document.querySelector('#toast').textContent='시안: 새 매장을 추가했습니다. 실제 저장은 하지 않습니다.';document.querySelector('#toast').style.display='block';setTimeout(()=>document.querySelector('#toast').style.display='none',2500);};
document.querySelector('#open-site').onclick=e=>{if(selected==='brea')return;e.preventDefault();document.querySelector('#site-gantt').click();};render();if(new URLSearchParams(location.search).has('add'))openDialog();

function refreshMapClock() {
  updateMapClock();
  setTimeout(refreshMapClock, 60000 - Date.now() % 60000);
}
refreshMapClock();
document.addEventListener('visibilitychange', () => { if (!document.hidden) updateMapClock(); });
document.addEventListener('aloha:settings-changed', () => updateMapClock());
